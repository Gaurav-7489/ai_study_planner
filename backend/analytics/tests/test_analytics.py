from datetime import date, datetime, timedelta, timezone as dt_tz
from io import StringIO

from django.core import mail
from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings

from analytics import services
from analytics.models import ReminderLog
from planner import planning
from planner.models import Availability, Exam, StudySession, Subject, Topic
from planner.tests.helpers import auth_client, make_subject, make_user
from planner.timeutil import local_today
from quizzes.models import Quiz, TopicMastery

TODAY = date(2030, 3, 6)  # Wednesday


def done(user, topic, day, minutes, hour=10, kind="study"):
    at = datetime(day.year, day.month, day.day, hour, 0, tzinfo=dt_tz.utc)
    return StudySession.objects.create(user=user, topic=topic, date=day, minutes=minutes, kind=kind, status="completed", completed_at=at)


class DashboardTests(TestCase):
    def test_empty_account_returns_well_formed_empty_metrics(self):
        user = make_user("new@example.com")
        data = services.dashboard(user, today=TODAY)
        self.assertFalse(data["has_data"])
        self.assertIsNone(data["completion_percent"])
        self.assertEqual((data["streak_days"], data["quiz_trend"], data["mastery"], data["upcoming_exams"]), (0, [], [], []))
        self.assertEqual(len(data["weekly_hours"]), 8)
        self.assertTrue(all(w["hours"] == 0 for w in data["weekly_hours"]))
        self.assertEqual(auth_client(user).get("/api/dashboard/").status_code, 200)

    def test_completion_streak_weekly_hours(self):
        user = make_user("s@example.com")
        subject = make_subject(user, topics=(("A", 3, 100), ("B", 3, 100)), exam=TODAY + timedelta(days=10))
        a, b = subject.topics.all()
        done(user, a, TODAY - timedelta(days=2), 60)
        done(user, a, TODAY - timedelta(days=1), 60)   # A: 120 > estimate 100 -> capped at 100
        done(user, b, TODAY, 50)
        done(user, b, TODAY - timedelta(days=1), 30, kind="revision")  # revision never counts as coverage
        data = services.dashboard(user, today=TODAY)
        self.assertEqual(data["completion_percent"], 75.0)  # (100 + 50) / 200
        self.assertEqual(data["streak_days"], 3)
        this_week = data["weekly_hours"][-1]
        self.assertEqual((this_week["week_start"], this_week["minutes"]), ("2030-03-04", 60 + 60 + 30 + 50))  # Mon + Tue + Tue revision + Wed
        self.assertEqual(data["upcoming_exams"][0]["days_remaining"], 10)

    def test_streak_survives_until_end_of_today_and_breaks_after_a_gap(self):
        user = make_user("s@example.com")
        topic = make_subject(user).topics.first()
        done(user, topic, TODAY - timedelta(days=1), 30)
        done(user, topic, TODAY - timedelta(days=2), 30)
        self.assertEqual(services.dashboard(user, today=TODAY)["streak_days"], 2)  # nothing yet today: not broken
        self.assertEqual(services.dashboard(user, today=TODAY + timedelta(days=1))["streak_days"], 0)  # a full day missed

    def test_streak_uses_student_timezone(self):
        user = make_user("k@example.com", timezone="Asia/Kolkata")
        topic = make_subject(user).topics.first()
        # 20:00 UTC on Mar 5 is already Mar 6 01:30 in Kolkata
        StudySession.objects.create(user=user, topic=topic, date=TODAY, minutes=30, status="completed",
                                    completed_at=datetime(2030, 3, 5, 20, 0, tzinfo=dt_tz.utc))
        self.assertEqual(services.dashboard(user, today=TODAY)["streak_days"], 1)

    def test_quiz_trend_and_mastery_come_from_real_rows(self):
        user = make_user("s@example.com")
        topic = make_subject(user, topics=(("A", 3, 60), ("B", 3, 60))).topics.first()
        quiz = Quiz.objects.create(title="q", topic_key="a")
        from quizzes.models import QuizAttempt
        QuizAttempt.objects.create(user=user, quiz=quiz, topic=topic, total_questions=5, correct_count=2, score_percent=40, low_score=True)
        TopicMastery.objects.create(user=user, topic=topic, mastery=40.0, priority_boost=1, attempts=1)
        data = services.dashboard(user, today=local_today(user))
        self.assertEqual([t["score"] for t in data["quiz_trend"]], [40.0])
        self.assertEqual(data["average_quiz_score"], 40.0)
        self.assertEqual(data["mastery"][0]["mastery"], 40.0)          # weakest first
        self.assertIsNone(data["mastery"][1]["mastery"])               # not attempted -> None, not a fake 0

    def test_dashboard_only_counts_own_data(self):
        a, b = make_user("a@example.com"), make_user("b@example.com")
        done(a, make_subject(a).topics.first(), TODAY, 60)
        self.assertEqual(services.dashboard(b, today=TODAY)["total_completed_hours"], 0)


class ReminderCommandTests(TestCase):
    def setUp(self):
        self.user = make_user("r@example.com", first_name="Riya")
        today = local_today(self.user)
        for d in range(7):
            Availability.objects.create(user=self.user, weekday=d, minutes=90)
        make_subject(self.user, topics=(("Trees", 3, 90), ("Graphs", 4, 90)), exam=today + timedelta(days=9))
        planning.generate_plan(self.user, today=today)

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_sends_tasks_for_local_day_once(self):
        out = StringIO()
        call_command("send_reminders", stdout=out)
        self.assertEqual(len(mail.outbox), 1)
        msg = mail.outbox[0]
        self.assertEqual(msg.to, ["r@example.com"])
        self.assertIn("Hi Riya", msg.body)
        self.assertIn("Maths: Graphs - 1h 30m", msg.body)  # the single session planned for today
        self.assertIn("Reminders sent: 1", out.getvalue())
        call_command("send_reminders", stdout=StringIO())   # second run same local day: idempotent
        self.assertEqual(len(mail.outbox), 1)
        call_command("send_reminders", "--force", stdout=StringIO())
        self.assertEqual(len(mail.outbox), 2)
        self.assertEqual(ReminderLog.objects.count(), 1)

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_skips_disabled_and_students_without_tasks(self):
        quiet = make_user("q@example.com", reminders_enabled=False)
        empty = make_user("e@example.com")
        call_command("send_reminders", stdout=StringIO())
        self.assertEqual([m.to for m in mail.outbox], [["r@example.com"]])

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_only_planned_tasks_are_listed(self):
        today = local_today(self.user)
        StudySession.objects.filter(user=self.user, date=today).update(status="completed")
        out = StringIO()
        call_command("send_reminders", stdout=out)
        self.assertEqual(len(mail.outbox), 0)  # nothing left to do today -> no email
        self.assertIn("Reminders sent: 0", out.getvalue())

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_uses_each_students_local_day(self):
        tomorrow = local_today(self.user) + timedelta(days=1)
        call_command("send_reminders", "--date", tomorrow.isoformat(), stdout=StringIO())
        self.assertIn(tomorrow.strftime("%d %B %Y"), mail.outbox[0].body)


@override_settings(DEBUG=True)
class SeedDemoTests(TestCase):
    def test_seed_is_idempotent_and_complete(self):
        call_command("seed_demo", stdout=StringIO())
        snapshot = (Subject.objects.count(), Topic.objects.count(), Exam.objects.count(), Quiz.objects.count(),
                    StudySession.objects.count())
        call_command("seed_demo", stdout=StringIO())
        self.assertEqual(snapshot, (Subject.objects.count(), Topic.objects.count(), Exam.objects.count(), Quiz.objects.count(),
                                    StudySession.objects.count()))
        self.assertEqual(snapshot[0], 4)
        self.assertGreaterEqual(snapshot[3], 8)
        c = auth_client_for("demo.student@example.com", "DemoStudent#2026")
        self.assertEqual(c.get("/api/subjects/").data["count"], 4)
        self.assertGreater(c.get("/api/plan/today/").data["planned_minutes"], 0)
        # demo quiz answer keys are valid
        quiz = Quiz.objects.filter(owner__isnull=True).first()
        for q in quiz.questions.all():
            self.assertLess(q.correct_index, len(q.choices))

    @override_settings(DEBUG=False)
    def test_refuses_outside_development(self):
        with self.assertRaises(CommandError):
            call_command("seed_demo", stdout=StringIO())


def auth_client_for(email, password):
    from rest_framework.test import APIClient
    c = APIClient()
    r = c.post("/api/auth/login/", {"email": email, "password": password}, format="json")
    assert r.status_code == 200, r.content
    c.credentials(HTTP_AUTHORIZATION="Bearer " + r.data["access"])
    return c
