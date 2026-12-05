"""Database-level planner tests: persistence, history, idempotency, concurrency, day boundaries."""
import threading
from datetime import date, datetime, timedelta, timezone as dt_tz

from django.db import connection
from django.test import TestCase, TransactionTestCase

from planner import planning
from planner.models import Availability, BlockedDate, PlanSummary, StudySession

from .helpers import auth_client, make_subject, make_user

TODAY = date(2030, 3, 4)  # Monday


def setup_student(email="s@example.com", exam_in=10, minutes=(("A", 3, 120), ("B", 4, 120)), avail=120, tz="UTC", base=TODAY):
    user = make_user(email, timezone=tz)
    for d in range(7):
        Availability.objects.create(user=user, weekday=d, minutes=avail)
    subject = make_subject(user, "Maths", exam=base + timedelta(days=exam_in), topics=minutes)
    return user, subject


class GenerationTests(TestCase):
    def test_generate_creates_future_sessions_and_summary(self):
        user, subject = setup_student()
        result = planning.generate_plan(user, today=TODAY)
        sessions = StudySession.objects.filter(user=user)
        self.assertTrue(sessions.exists())
        self.assertTrue(all(s.status == "planned" and s.date >= TODAY for s in sessions))
        self.assertEqual(sum(s.minutes for s in sessions.filter(kind="study")), 240)
        self.assertFalse(result["has_shortfall"])
        self.assertEqual(PlanSummary.objects.get(user=user).generation_count, 1)

    def test_repeat_generation_keeps_session_ids_and_reports_no_change(self):
        user, _ = setup_student()
        planning.generate_plan(user, today=TODAY)
        ids = set(StudySession.objects.filter(user=user).values_list("id", flat=True))
        again = planning.generate_plan(user, today=TODAY)
        self.assertEqual(ids, set(StudySession.objects.filter(user=user).values_list("id", flat=True)))
        self.assertFalse(again["changed"])
        self.assertEqual((again["sessions_created"], again["sessions_removed"]), (0, 0))

    def test_history_preserved_and_completed_minutes_reduce_remaining_work(self):
        user, subject = setup_student()
        planning.generate_plan(user, today=TODAY)
        first = StudySession.objects.filter(user=user, kind="study").order_by("date", "id").first()
        done, _ = planning.complete_session(user, first.id, today=TODAY)
        second = StudySession.objects.filter(user=user, kind="study", status="planned", date=TODAY).exclude(pk=first.pk).first()
        skipped_id = second.id if second else None
        if second:
            planning.skip_session(user, second.id, today=TODAY)
        planning.generate_plan(user, today=TODAY)
        first.refresh_from_db()
        self.assertEqual(first.status, "completed")
        if skipped_id:
            self.assertEqual(StudySession.objects.get(pk=skipped_id).status, "skipped")
        study_planned = sum(s.minutes for s in StudySession.objects.filter(user=user, kind="study", status="planned"))
        completed = sum(s.minutes for s in StudySession.objects.filter(user=user, kind="study", status="completed"))
        # remaining planned + completed covers the whole syllabus (plus any remedial boost after the skip)
        self.assertGreaterEqual(study_planned + completed, 240)

    def test_revision_completion_does_not_count_as_study(self):
        user, subject = setup_student()
        planning.generate_plan(user, today=TODAY)
        rev = StudySession.objects.filter(user=user, kind="revision").first()
        StudySession.objects.filter(pk=rev.pk).update(status="completed")
        inp = planning.load_plan_input(user, TODAY)
        self.assertTrue(all(t.completed_minutes == 0 for t in inp.topics))

    def test_blocked_date_added_then_regenerate_moves_sessions(self):
        user, _ = setup_student(exam_in=6)
        planning.generate_plan(user, today=TODAY)
        day = TODAY + timedelta(days=1)
        self.assertTrue(StudySession.objects.filter(user=user, date=day).exists())
        BlockedDate.objects.create(user=user, date=day)
        planning.generate_plan(user, today=TODAY)
        self.assertFalse(StudySession.objects.filter(user=user, date=day).exists())

    def test_shortfall_is_persisted_and_visible_via_api(self):
        from planner.timeutil import local_today
        user, _ = setup_student(exam_in=1, minutes=(("A", 3, 400),), avail=120, base=local_today(make_user("tmp@example.com")))
        client = auth_client(user)
        resp = client.post("/api/plan/generate/")
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertTrue(resp.data["has_shortfall"])
        subj = resp.data["subjects"][0]
        self.assertGreater(subj["unscheduled_minutes"], 0)
        stored = client.get("/api/plan/summary/").data
        self.assertEqual(stored["summary"]["total_unscheduled_minutes"], resp.data["total_unscheduled_minutes"])


class SessionActionTests(TestCase):
    def setUp(self):
        self.user, self.subject = setup_student()
        planning.generate_plan(self.user, today=TODAY)
        self.session = StudySession.objects.filter(user=self.user, date=TODAY, kind="study").first()

    def test_complete_is_idempotent_and_blocks_future(self):
        s, changed = planning.complete_session(self.user, self.session.id, today=TODAY)
        self.assertTrue(changed)
        _, changed_again = planning.complete_session(self.user, self.session.id, today=TODAY)
        self.assertFalse(changed_again)
        future = StudySession.objects.filter(user=self.user, date__gt=TODAY).first()
        from rest_framework.exceptions import ValidationError
        with self.assertRaises(ValidationError):
            planning.complete_session(self.user, future.id, today=TODAY)

    def test_other_students_cannot_act_on_session(self):
        other = make_user("other@example.com")
        c = auth_client(other)
        for action in ("complete", "skip"):
            self.assertEqual(c.post(f"/api/sessions/{self.session.id}/{action}/").status_code, 404)
        self.assertEqual(c.get("/api/sessions/").data["count"], 0)

    def test_completed_session_cannot_be_skipped_and_skipped_cannot_be_completed(self):
        planning.complete_session(self.user, self.session.id, today=TODAY)
        with self.assertRaises(planning.Conflict):
            planning.skip_session(self.user, self.session.id, today=TODAY)
        other = StudySession.objects.filter(user=self.user, date=TODAY, status="planned").first() or \
            StudySession.objects.filter(user=self.user, status="planned").first()
        planning.skip_session(self.user, other.id, today=TODAY)
        with self.assertRaises(planning.Conflict):
            planning.complete_session(self.user, other.id, today=TODAY)

    def test_session_api_complete_and_skip_with_real_clock(self):
        from planner.timeutil import local_today
        from quizzes.models import TopicMastery
        user, _ = setup_student("api@example.com", base=local_today(make_user("tmp2@example.com")))
        c = auth_client(user)
        self.assertEqual(c.post("/api/plan/generate/").status_code, 200)
        today = c.get("/api/plan/today/").data
        self.assertGreaterEqual(len(today["sessions"]), 2)
        a, b = today["sessions"][0], today["sessions"][1]
        r = c.post(f"/api/sessions/{a['id']}/complete/")
        self.assertEqual((r.status_code, r.data["session"]["status"]), (200, "completed"))
        r = c.post(f"/api/sessions/{b['id']}/skip/")
        self.assertEqual((r.status_code, r.data["session"]["status"], r.data["replanned"]), (200, "skipped", True))
        self.assertEqual(TopicMastery.objects.get(user=user, topic_id=b["topic"]).priority_boost, 1)
        again = c.post(f"/api/sessions/{b['id']}/skip/")  # duplicate trigger: no second boost
        self.assertEqual((again.status_code, again.data["replanned"]), (200, False))
        self.assertEqual(TopicMastery.objects.get(user=user, topic_id=b["topic"]).priority_boost, 1)
        self.assertEqual(c.post(f"/api/sessions/{a['id']}/skip/").status_code, 409)


class DateBoundaryTests(TestCase):
    def test_local_day_uses_student_timezone(self):
        from planner.timeutil import local_today
        now = datetime(2030, 3, 4, 20, 30, tzinfo=dt_tz.utc)  # 20:30 UTC
        kolkata = make_user("k@example.com", timezone="Asia/Kolkata")      # UTC+5:30 -> already Mar 5
        la = make_user("la@example.com", timezone="America/Los_Angeles")   # UTC-8 -> still Mar 4
        self.assertEqual(local_today(kolkata, now), date(2030, 3, 5))
        self.assertEqual(local_today(la, now), date(2030, 3, 4))

    def test_midnight_rollover_marks_yesterdays_planned_sessions_missed(self):
        user, _ = setup_student()
        planning.generate_plan(user, today=TODAY)
        planned_today = StudySession.objects.filter(user=user, date=TODAY, status="planned").count()
        self.assertGreater(planned_today, 0)
        # 23:59 local on the same day: nothing missed
        self.assertEqual(planning.reconcile_missed(user, today=TODAY)["missed_sessions"], 0)
        # next local day: untouched sessions become missed
        res = planning.reconcile_missed(user, today=TODAY + timedelta(days=1))
        self.assertEqual(res["missed_sessions"], planned_today)
        self.assertEqual(StudySession.objects.filter(user=user, date=TODAY, skip_source="expired").count(), planned_today)


class OverlappingRequestTests(TransactionTestCase):
    """Two simultaneous generate requests must serialise and leave a consistent plan."""

    def test_parallel_generation_is_safe(self):
        user, _ = setup_student(exam_in=14)
        errors, results = [], []

        def worker():
            try:
                results.append(planning.generate_plan(user, today=TODAY))
            except Exception as exc:  # pragma: no cover - failure path is asserted below
                errors.append(exc)
            finally:
                connection.close()

        threads = [threading.Thread(target=worker) for _ in range(4)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(errors, [])
        sessions = StudySession.objects.filter(user=user, status="planned")
        keys = [(s.date, s.topic_id, s.kind) for s in sessions]
        self.assertEqual(len(keys), len(set(keys)), "duplicate sessions created by overlapping requests")
        self.assertEqual(sum(s.minutes for s in sessions.filter(kind="study")), 240)
        self.assertEqual(PlanSummary.objects.get(user=user).generation_count, 4)
