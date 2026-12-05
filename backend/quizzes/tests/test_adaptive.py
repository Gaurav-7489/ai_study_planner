from datetime import timedelta
from io import StringIO
from unittest import mock

import anthropic
try:
    import httpx2 as httpx  # the anthropic SDK's HTTP client
except ImportError:  # older SDKs
    import httpx
from django.core.management import call_command
from django.test import TestCase, override_settings

from planner import planning
from planner.models import Availability, StudySession
from planner.tests.helpers import auth_client, make_subject, make_user
from planner.timeutil import local_today
from quizzes import ai, mastery, rules, services
from quizzes.models import Question, Quiz, QuizAttempt, TopicMastery


def student_with_plan(email="s@example.com"):
    user = make_user(email)
    today = local_today(user)
    for d in range(7):
        Availability.objects.create(user=user, weekday=d, minutes=120)
    subject = make_subject(user, "Maths", exam=today + timedelta(days=14),
                           topics=(("Algebra", 3, 120), ("Calculus", 4, 120)))
    planning.generate_plan(user, today=today)
    return user, subject, today


def bank_quiz(topic_name="Algebra", n=5):
    quiz = Quiz.objects.create(title=f"{topic_name} bank", topic_key=topic_name)
    for i in range(n):
        Question.objects.create(quiz=quiz, position=i, text=f"Question {i}?", choices=["right", "wrong 1", "wrong 2", "wrong 3"],
                                correct_index=0, explanation="because")
    return quiz


def submit(client, quiz, topic, right):
    qs = list(quiz.questions.all())
    answers = [{"question": q.id, "selected": 0 if i < right else 1} for i, q in enumerate(qs)]
    return client.post(f"/api/quizzes/{quiz.id}/submit/", {"topic": topic.id, "answers": answers}, format="json")


class QuizApiTests(TestCase):
    def setUp(self):
        self.user, self.subject, self.today = student_with_plan()
        self.topic = self.subject.topics.get(name="Algebra")
        self.quiz = bank_quiz()
        self.c = auth_client(self.user)

    def test_answer_key_hidden_until_submission(self):
        detail = self.c.get(f"/api/quizzes/{self.quiz.id}/").data
        self.assertEqual(len(detail["questions"]), 5)
        for q in detail["questions"]:
            self.assertEqual(set(q), {"id", "text", "choices"})
        listing = self.c.get(f"/api/quizzes/?topic={self.topic.id}")
        self.assertEqual(listing.data["count"], 1)
        self.assertNotIn("correct_index", str(listing.data) + str(detail))
        start = self.c.post(f"/api/topics/{self.topic.id}/quiz/", {"source": "auto"}, format="json")
        self.assertEqual(start.data["generation"]["source"], "bank")
        self.assertNotIn("correct_index", str(start.data))

    def test_submit_scores_server_side_and_reveals_answers(self):
        resp = submit(self.c, self.quiz, self.topic, right=4)
        self.assertEqual(resp.status_code, 201, resp.content)
        attempt = resp.data["attempt"]
        self.assertEqual((attempt["correct_count"], attempt["total_questions"], attempt["score_percent"]), (4, 5, 80.0))
        self.assertTrue(all("correct_index" in a for a in attempt["answers"]))
        history = self.c.get("/api/attempts/")
        self.assertEqual(history.data["count"], 1)
        self.assertEqual(self.c.get(f"/api/attempts/{attempt['id']}/").status_code, 200)
        self.assertFalse(resp.data["adaptation"]["low_score"])

    def test_invalid_submissions_rejected(self):
        q = self.quiz.questions.first()
        base = {"topic": self.topic.id}
        self.assertEqual(self.c.post(f"/api/quizzes/{self.quiz.id}/submit/", {**base, "answers": [{"question": 99999, "selected": 0}]}, format="json").status_code, 400)
        self.assertEqual(self.c.post(f"/api/quizzes/{self.quiz.id}/submit/", {**base, "answers": [{"question": q.id, "selected": 9}]}, format="json").status_code, 400)
        self.assertEqual(self.c.post(f"/api/quizzes/{self.quiz.id}/submit/", {**base, "answers": [{"question": q.id, "selected": 0}, {"question": q.id, "selected": 1}]}, format="json").status_code, 400)
        other_topic = self.subject.topics.get(name="Calculus")
        self.assertEqual(self.c.post(f"/api/quizzes/{self.quiz.id}/submit/", {"topic": other_topic.id, "answers": []}, format="json").status_code, 400)
        self.assertEqual(QuizAttempt.objects.count(), 0)

    def test_other_students_cannot_use_my_topic_or_private_quiz_or_attempts(self):
        quiz, _ = services.get_or_create_quiz(self.user, self.topic, "rules")
        eve = make_user("eve@example.com")
        ce = auth_client(eve)
        self.assertEqual(ce.get(f"/api/quizzes/{quiz.id}/").status_code, 404)
        self.assertEqual(ce.post(f"/api/topics/{self.topic.id}/quiz/", {}, format="json").status_code, 404)
        self.assertEqual(ce.get(f"/api/topics/{self.topic.id}/tip/").status_code, 404)
        self.assertEqual(submit(ce, self.quiz, self.topic, 5).status_code, 400)  # topic not eve's
        a = submit(self.c, self.quiz, self.topic, 3).data["attempt"]["id"]
        self.assertEqual(ce.get(f"/api/attempts/{a}/").status_code, 404)
        self.assertEqual(ce.get("/api/attempts/").data["count"], 0)
        self.assertEqual(ce.get("/api/mastery/").data["count"], 0)


class LowScoreAdaptationTests(TestCase):
    def setUp(self):
        self.user, self.subject, self.today = student_with_plan()
        self.topic = self.subject.topics.get(name="Algebra")
        self.quiz = bank_quiz()
        self.c = auth_client(self.user)

    def planned_minutes(self):
        return sum(s.minutes for s in StudySession.objects.filter(user=self.user, topic=self.topic, status="planned", kind="study"))

    def test_below_60_boosts_topic_and_regenerates_remaining_plan(self):
        before = self.planned_minutes()
        resp = submit(self.c, self.quiz, self.topic, right=2)  # 40%
        self.assertEqual(resp.status_code, 201)
        self.assertTrue(resp.data["adaptation"]["low_score"])
        self.assertTrue(resp.data["adaptation"]["replanned"])
        m = TopicMastery.objects.get(user=self.user, topic=self.topic)
        self.assertEqual((m.priority_boost, m.mastery), (1, 40.0))
        self.assertGreater(self.planned_minutes(), before)  # extra remedial minutes were scheduled

    def test_exactly_60_percent_does_not_trigger(self):
        before = self.planned_minutes()
        resp = submit(self.c, self.quiz, self.topic, right=3)  # 3/5 = 60%
        self.assertEqual(float(resp.data["attempt"]["score_percent"]), 60.0)
        self.assertFalse(resp.data["adaptation"]["low_score"])
        self.assertFalse(resp.data["adaptation"]["replanned"])
        self.assertEqual(TopicMastery.objects.get(user=self.user, topic=self.topic).priority_boost, 0)
        self.assertEqual(self.planned_minutes(), before)

    def test_threshold_helper_boundaries(self):
        self.assertTrue(mastery.is_low_score(59, 100))
        self.assertFalse(mastery.is_low_score(60, 100))
        self.assertFalse(mastery.is_low_score(3, 5))
        self.assertTrue(mastery.is_low_score(1, 3))   # 33%
        self.assertFalse(mastery.is_low_score(2, 3))  # 66%
        self.assertTrue(mastery.is_low_score(0, 5))

    def test_strong_score_releases_a_boost_level(self):
        submit(self.c, self.quiz, self.topic, right=1)
        self.assertEqual(TopicMastery.objects.get(user=self.user, topic=self.topic).priority_boost, 1)
        submit(self.c, self.quiz, self.topic, right=5)
        m = TopicMastery.objects.get(user=self.user, topic=self.topic)
        self.assertEqual(m.priority_boost, 0)
        self.assertEqual(m.mastery, 68.0)  # 0.6 * 100 + 0.4 * 20


class MissedSessionTests(TestCase):
    def setUp(self):
        self.user, self.subject, self.today = student_with_plan()
        self.tomorrow = self.today + timedelta(days=1)

    def todays(self):
        return StudySession.objects.filter(user=self.user, date=self.today, status="planned")

    def test_explicit_skip_boosts_carries_forward_and_replans(self):
        s = self.todays().filter(kind="study").first()
        topic_id = s.topic_id
        before = sum(x.minutes for x in StudySession.objects.filter(user=self.user, status="planned", topic_id=topic_id, kind="study"))
        _, plan = planning.skip_session(self.user, s.id, today=self.today)
        self.assertTrue(plan["changed"])
        m = TopicMastery.objects.get(user=self.user, topic_id=topic_id)
        self.assertEqual(m.priority_boost, 1)
        s.refresh_from_db()
        self.assertEqual((s.status, s.skip_source), ("skipped", "user"))
        after = sum(x.minutes for x in StudySession.objects.filter(user=self.user, status="planned", topic_id=topic_id, kind="study"))
        # the skipped minutes (and a remedial top-up) are carried forward to later days
        self.assertGreaterEqual(after + s.minutes, before)

    def test_duplicate_skip_does_not_boost_twice(self):
        s = self.todays().filter(kind="study").first()
        planning.skip_session(self.user, s.id, today=self.today)
        _, plan = planning.skip_session(self.user, s.id, today=self.today)
        self.assertIsNone(plan)
        self.assertEqual(TopicMastery.objects.get(user=self.user, topic_id=s.topic_id).priority_boost, 1)

    def test_expired_sessions_become_missed_boosted_and_replanned(self):
        planned_today = list(self.todays())
        topics = {s.topic_id for s in planned_today}
        res = planning.reconcile_missed(self.user, today=self.tomorrow)
        self.assertEqual(res["missed_sessions"], len(planned_today))
        self.assertTrue(res["replanned"])
        self.assertEqual(StudySession.objects.filter(user=self.user, date=self.today, status="skipped", skip_source="expired").count(), len(planned_today))
        for t in topics:
            self.assertEqual(TopicMastery.objects.get(user=self.user, topic_id=t).priority_boost, 1)
        self.assertFalse(StudySession.objects.filter(user=self.user, status="planned", date__lt=self.tomorrow).exists())
        self.assertTrue(StudySession.objects.filter(user=self.user, status="planned", date__gte=self.tomorrow).exists())

    def test_reconcile_twice_is_idempotent(self):
        planning.reconcile_missed(self.user, today=self.tomorrow)
        snapshot = (sorted(StudySession.objects.values_list("id", "status", "date", "minutes")),
                    sorted(TopicMastery.objects.values_list("topic_id", "priority_boost")))
        again = planning.reconcile_missed(self.user, today=self.tomorrow)
        self.assertEqual(again["missed_sessions"], 0)
        self.assertFalse(again["replanned"])
        self.assertEqual(snapshot, (sorted(StudySession.objects.values_list("id", "status", "date", "minutes")),
                                    sorted(TopicMastery.objects.values_list("topic_id", "priority_boost"))))

    def test_management_command_is_idempotent_and_handles_all_students(self):
        other, _, _ = student_with_plan("o@example.com")
        with mock.patch("planner.management.commands.process_missed_sessions.local_today", return_value=self.tomorrow):
            out = StringIO()
            call_command("process_missed_sessions", stdout=out)
            first = out.getvalue()
            out2 = StringIO()
            call_command("process_missed_sessions", stdout=out2)
        self.assertIn("2 student(s)", first)
        self.assertNotIn("0 missed session(s) processed", first)
        self.assertIn("0 missed session(s) processed", out2.getvalue())
        self.assertGreater(TopicMastery.objects.filter(user=other).count(), 0)

    def test_planner_page_open_reconciles_without_scheduler(self):
        # simulate "yesterday's" untouched session by moving a planned session into the past
        s = self.todays().filter(kind="study").first()
        StudySession.objects.filter(pk=s.pk).update(date=self.today - timedelta(days=1))
        resp = auth_client(self.user).get("/api/plan/today/")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["reconciled"]["missed_sessions"], 1)
        self.assertTrue(resp.data["reconciled"]["replanned"])
        s.refresh_from_db()
        self.assertEqual((s.status, s.skip_source), ("skipped", "expired"))

    def test_completed_sessions_are_never_marked_missed(self):
        s = self.todays().filter(kind="study").first()
        planning.complete_session(self.user, s.id, today=self.today)
        planning.reconcile_missed(self.user, today=self.tomorrow)
        s.refresh_from_db()
        self.assertEqual(s.status, "completed")


GOOD_AI = [{"text": f"What is fact {i} about algebra?", "choices": ["a", "b", "c", "d"], "correct_index": i % 4,
            "explanation": "x"} for i in range(5)]


class AiFallbackTests(TestCase):
    def setUp(self):
        self.user, self.subject, _ = student_with_plan()
        self.topic = self.subject.topics.get(name="Algebra")
        self.topic.notes = "Variable: a symbol for an unknown value\nEquation: a statement that two expressions are equal"
        self.topic.save()

    @override_settings(ANTHROPIC_API_KEY="")
    def test_missing_key_falls_back_to_rules(self):
        quiz, info = services.get_or_create_quiz(self.user, self.topic, "ai")
        self.assertEqual((info["source"], info["fallback_reason"]), ("rules", "no_key"))
        self.assertEqual(quiz.source, "rules")
        self.assertGreaterEqual(quiz.questions.count(), 3)
        self.assertTrue(any("Variable" in q.text for q in quiz.questions.all()))

    @override_settings(ANTHROPIC_API_KEY="test-key")
    def test_provider_failure_falls_back_to_rules(self):
        failing = mock.Mock()
        failing.messages.create.side_effect = anthropic.APIConnectionError(request=httpx.Request("POST", "https://api.anthropic.com"))
        with mock.patch.object(ai, "_client", return_value=failing):
            quiz, info = services.get_or_create_quiz(self.user, self.topic, "ai")
            tip = services.study_tip(self.user, self.topic)
        self.assertEqual((info["source"], info["fallback_reason"]), ("rules", "provider_error"))
        self.assertEqual((tip["source"], tip["fallback_reason"]), ("rules", "provider_error"))
        self.assertGreaterEqual(quiz.questions.count(), 3)

    @override_settings(ANTHROPIC_API_KEY="test-key")
    def test_timeout_falls_back(self):
        failing = mock.Mock()
        failing.messages.create.side_effect = anthropic.APITimeoutError(request=httpx.Request("POST", "https://api.anthropic.com"))
        with mock.patch.object(ai, "_client", return_value=failing):
            _, info = services.get_or_create_quiz(self.user, self.topic, "ai")
        self.assertEqual(info["fallback_reason"], "timeout")

    @override_settings(ANTHROPIC_API_KEY="test-key")
    def test_invalid_model_output_is_rejected_then_falls_back(self):
        for garbage in ("not json at all", '[{"text": "Q?", "choices": ["only one"], "correct_index": 0}]',
                        '[{"text": "A valid looking question?", "choices": ["a","b"], "correct_index": 7}]'):
            with mock.patch.object(ai, "_complete", return_value=garbage):
                quiz, info = services.get_or_create_quiz(self.user, self.topic, "ai")
            self.assertEqual((info["source"], info["fallback_reason"]), ("rules", "invalid_output"), garbage)
        self.assertEqual(Quiz.objects.filter(source="ai").count(), 0)  # nothing invalid was saved

    @override_settings(ANTHROPIC_API_KEY="test-key")
    def test_valid_ai_output_is_validated_and_saved(self):
        import json
        with mock.patch.object(ai, "_complete", return_value="Here you go:\n" + json.dumps(GOOD_AI)):
            quiz, info = services.get_or_create_quiz(self.user, self.topic, "ai")
        self.assertEqual((info["source"], info["fallback_reason"]), ("ai", None))
        self.assertEqual(quiz.questions.count(), 5)
        self.assertEqual(quiz.owner, self.user)

    def test_validate_questions_drops_bad_items_but_keeps_good(self):
        mixed = GOOD_AI + [{"text": "x", "choices": ["a", "a"], "correct_index": 0}, "junk", {"text": "ok question?", "choices": ["a", "b"], "correct_index": True}]
        self.assertEqual(len(ai.validate_questions(mixed)), 5)
        with self.assertRaises(ai.AIUnavailable):
            ai.validate_questions(GOOD_AI[:2])

    @override_settings(ANTHROPIC_API_KEY="")
    def test_rules_quiz_is_deterministic_and_has_valid_answer_keys(self):
        a, b = rules.generate_questions(self.topic), rules.generate_questions(self.topic)
        self.assertEqual(a, b)
        for q in a:
            self.assertLess(q["correct_index"], len(q["choices"]))
            self.assertEqual(len(set(q["choices"])), len(q["choices"]))

    @override_settings(ANTHROPIC_API_KEY="")
    def test_end_to_end_via_api_without_key(self):
        c = auth_client(self.user)
        r = c.post(f"/api/topics/{self.topic.id}/quiz/", {"source": "ai"}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["generation"]["fallback_reason"], "no_key")
        self.assertNotIn("correct_index", str(r.data["quiz"]))
        self.assertEqual(c.get(f"/api/topics/{self.topic.id}/tip/").data["source"], "rules")


class AdminQuizManagementTests(TestCase):
    def setUp(self):
        self.admin = make_user("admin@example.com", role="admin")
        self.student = make_user("s@example.com")
        self.ca, self.cs = auth_client(self.admin), auth_client(self.student)

    def test_admin_can_author_quiz_and_questions_with_validation(self):
        quiz = self.ca.post("/api/admin/quizzes/", {"title": "Trees", "topic_key": "Binary Trees"}, format="json")
        self.assertEqual(quiz.status_code, 201, quiz.content)
        self.assertEqual(quiz.data["topic_key"], "binary trees")
        good = {"quiz": quiz.data["id"], "text": "What is the root?", "choices": ["top node", "leaf"], "correct_index": 0}
        self.assertEqual(self.ca.post("/api/admin/questions/", good, format="json").status_code, 201)
        for bad in ({"correct_index": 5}, {"choices": ["same", "same"]}, {"choices": ["only"]}):
            self.assertEqual(self.ca.post("/api/admin/questions/", {**good, **bad}, format="json").status_code, 400, bad)
        listing = self.ca.get(f"/api/admin/questions/?quiz={quiz.data['id']}")
        self.assertEqual(listing.data["count"], 1)
        self.assertIn("correct_index", listing.data["results"][0])

    def test_student_cannot_reach_admin_quiz_endpoints(self):
        q = Quiz.objects.create(title="t", topic_key="x")
        for method, url in (("get", "/api/admin/quizzes/"), ("post", "/api/admin/quizzes/"), ("get", "/api/admin/questions/"),
                            ("delete", f"/api/admin/quizzes/{q.id}/")):
            self.assertEqual(getattr(self.cs, method)(url).status_code, 403, (method, url))
        self.assertTrue(Quiz.objects.filter(pk=q.id).exists())
