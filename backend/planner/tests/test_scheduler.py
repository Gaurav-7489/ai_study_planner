"""Unit tests for the pure scheduler (no database)."""
from collections import defaultdict
from datetime import date, timedelta
from unittest import TestCase

from planner.scheduler import (MAX_BLOCK_MIN, PlanInput, SubjectInput, TopicInput, build_plan, priority_score,
                               remedial_minutes, required_minutes, revision_target, round5)

TODAY = date(2030, 3, 4)  # a Monday
WEEK2H = [120] * 7


def plan(subjects, topics, weekly=WEEK2H, blocked=(), used=None, today=TODAY):
    return build_plan(PlanInput(today=today, subjects=subjects, topics=topics, weekly_minutes=weekly,
                                blocked_dates=set(blocked), used_minutes=used or {}))


def per_day(result, kind=None):
    out = defaultdict(int)
    for b in result.blocks:
        if kind is None or b.kind == kind:
            out[b.date] += b.minutes
    return out


def minutes_by_topic(result, kind="study"):
    out = defaultdict(int)
    for b in result.blocks:
        if b.kind == kind:
            out[b.topic_id] += b.minutes
    return out


def exam(days, sid=1, name="Maths"):
    return SubjectInput(sid, name, TODAY + timedelta(days=days))


class SchedulerTests(TestCase):
    def test_zero_availability_schedules_nothing_and_warns(self):
        r = plan([exam(10)], [TopicInput(1, 1, "A", 3, 120)], weekly=[0] * 7)
        self.assertEqual(r.blocks, [])
        self.assertEqual(r.total_unscheduled_minutes, 120)
        self.assertIn("no_availability", [w["code"] for w in r.warnings])
        self.assertTrue(r.has_shortfall)

    def test_too_few_days_reports_exact_unscheduled_minutes(self):
        # exam in 2 days -> only today and tomorrow (2 x 120 = 240 min), 600 required.
        r = plan([exam(2)], [TopicInput(1, 1, "A", 3, 600)])
        self.assertEqual(sum(per_day(r).values()), 240)
        rep = r.subjects[0]
        self.assertEqual((rep.required_minutes, rep.scheduled_minutes, rep.unscheduled_minutes), (600, 240, 360))
        self.assertEqual(rep.reason, "insufficient_capacity")
        self.assertEqual(rep.topics[0]["unscheduled_minutes"], 360)
        self.assertEqual(rep.revision_missing, rep.revision_target)  # no room left for revision

    def test_blocked_dates_get_no_sessions(self):
        blocked = [TODAY + timedelta(days=i) for i in (0, 1, 3)]
        r = plan([exam(8)], [TopicInput(1, 1, "A", 3, 400)], blocked=blocked)
        self.assertTrue(r.blocks)
        self.assertFalse({b.date for b in r.blocks} & set(blocked))

    def test_daily_limit_never_exceeded_across_subjects(self):
        subjects = [exam(6, 1, "A"), exam(7, 2, "B"), exam(9, 3, "C")]
        topics = [TopicInput(i, 1 + i % 3, f"T{i}", 2 + i % 4, 200) for i in range(1, 10)]
        topics = [TopicInput(t.id, 1 + (t.id - 1) % 3, t.name, t.difficulty, t.estimated_minutes) for t in topics]
        r = plan(subjects, topics, weekly=[90, 60, 120, 45, 150, 30, 0])
        weekly = [90, 60, 120, 45, 150, 30, 0]
        for day, minutes in per_day(r).items():
            self.assertLessEqual(minutes, weekly[day.weekday()], day)

    def test_used_minutes_today_reduce_capacity(self):
        r = plan([exam(5)], [TopicInput(1, 1, "A", 3, 500)], used={TODAY: 100})
        self.assertLessEqual(per_day(r)[TODAY], 20)

    def test_nothing_scheduled_on_or_after_exam_date(self):
        s = [exam(5, 1, "A"), exam(12, 2, "B")]
        t = [TopicInput(1, 1, "A1", 3, 200), TopicInput(2, 2, "B1", 3, 300)]
        r = plan(s, t)
        last = {1: TODAY + timedelta(days=4), 2: TODAY + timedelta(days=11)}
        topic_subject = {1: 1, 2: 2}
        for b in r.blocks:
            self.assertLessEqual(b.date, last[topic_subject[b.topic_id]], b)

    def test_conflicting_deadlines_protect_the_tight_exam(self):
        # A: 5 days to cover 300min; B: 20 days, same difficulty. A must be fully covered.
        s = [exam(5, 1, "A"), exam(20, 2, "B")]
        t = [TopicInput(1, 1, "A1", 3, 300), TopicInput(2, 2, "B1", 5, 300)]
        r = plan(s, t, weekly=[60] * 7)  # 5 days * 60 = 300: A exactly fits
        self.assertEqual(minutes_by_topic(r)[1], 300)
        self.assertEqual(r.subjects[0].unscheduled_minutes, 0)
        self.assertEqual(r.subjects[1].unscheduled_minutes, 0)

    def test_revision_reserved_just_before_exam_when_capacity_permits(self):
        r = plan([exam(10)], [TopicInput(1, 1, "A", 3, 200), TopicInput(2, 1, "B", 3, 200)])
        rep = r.subjects[0]
        self.assertEqual(rep.revision_target, revision_target(400))  # 80
        self.assertEqual((rep.revision_scheduled, rep.revision_missing, rep.unscheduled_minutes), (80, 0, 0))
        revision_days = [b.date for b in r.blocks if b.kind == "revision"]
        self.assertTrue(all(d >= TODAY + timedelta(days=7) for d in revision_days), revision_days)
        self.assertFalse(r.has_shortfall)

    def test_study_beats_revision_when_demand_exceeds_capacity(self):
        # 2 days x 60 = 120 capacity; study need 120 -> revision cannot be kept at all.
        r = plan([exam(2)], [TopicInput(1, 1, "A", 3, 120)], weekly=[60] * 7)
        rep = r.subjects[0]
        self.assertEqual(rep.unscheduled_minutes, 0)
        self.assertEqual(rep.revision_scheduled, 0)
        self.assertEqual(rep.revision_missing, rep.revision_target)
        self.assertTrue(r.has_shortfall)

    def test_weak_topic_is_prioritised_over_equal_topic(self):
        s = [exam(10)]
        base = dict(subject_id=1, difficulty=3, estimated_minutes=60)
        strong = TopicInput(1, name="Strong", mastery=95.0, **base)
        weak = TopicInput(2, name="Weak", mastery=30.0, boost=2, **base)
        r = plan(s, [strong, weak], weekly=[60] * 7)
        first_study = [b for b in r.blocks if b.kind == "study"][0]
        self.assertEqual(first_study.topic_id, 2)
        self.assertGreater(priority_score(weak, 10), priority_score(strong, 10))
        # and the weak topic gets extra remedial minutes
        self.assertEqual(remedial_minutes(weak), 25)
        self.assertGreater(minutes_by_topic(r)[2], minutes_by_topic(r)[1])

    def test_completed_study_is_subtracted_but_revision_is_not_counted(self):
        t = TopicInput(1, 1, "A", 3, 100, completed_minutes=70)
        self.assertEqual(required_minutes(t), 30)
        r = plan([exam(6)], [t])
        self.assertEqual(minutes_by_topic(r)[1], 30)
        full = TopicInput(1, 1, "A", 3, 100, completed_minutes=150)
        self.assertEqual(required_minutes(full), 0)

    def test_repeat_generation_is_deterministic(self):
        s = [exam(9, 1, "A"), exam(14, 2, "B")]
        t = [TopicInput(i, 1 + i % 2, f"T{i}", 1 + i % 5, 60 + 15 * i, mastery=None if i % 2 else 55.0) for i in range(1, 8)]
        a, b = plan(s, t), plan(s, t)
        self.assertEqual(a.blocks, b.blocks)
        self.assertEqual(a.summary_dict(), b.summary_dict())

    def test_ties_break_by_topic_id(self):
        t = [TopicInput(5, 1, "E", 3, 60), TopicInput(2, 1, "B", 3, 60)]
        r = plan([exam(10)], t, weekly=[60] * 7)
        first = [b for b in r.blocks if b.kind == "study"][0]
        self.assertEqual(first.topic_id, 2)

    def test_date_boundaries_exam_today_tomorrow_and_past(self):
        s = [exam(0, 1, "Today"), exam(1, 2, "Tomorrow"), exam(-3, 3, "Past")]
        t = [TopicInput(1, 1, "a", 3, 60), TopicInput(2, 2, "b", 3, 60), TopicInput(3, 3, "c", 3, 60)]
        r = plan(s, t)
        reasons = {rep.subject_id: rep.reason for rep in r.subjects}
        self.assertEqual(reasons[1], "exam_passed")
        self.assertEqual(reasons[3], "exam_passed")
        # exam tomorrow -> only today is usable
        self.assertEqual({b.date for b in r.blocks}, {TODAY})
        self.assertEqual({b.topic_id for b in r.blocks}, {2})

    def test_subject_without_exam_is_reported_not_scheduled(self):
        r = plan([SubjectInput(1, "NoDate", None)], [TopicInput(1, 1, "a", 3, 60)])
        self.assertEqual(r.blocks, [])
        self.assertEqual(r.subjects[0].reason, "no_exam_date")
        self.assertIn("no_exam_dates", [w["code"] for w in r.warnings])

    def test_per_topic_daily_cap_is_relaxed_when_capacity_would_be_wasted(self):
        # One 600-min topic, 3 days x 240 min: cap of 90/day would strand minutes; relaxed cap fits it.
        r = plan([exam(4)], [TopicInput(1, 1, "A", 3, 400)], weekly=[240] * 7)
        self.assertEqual(r.subjects[0].unscheduled_minutes, 0)
        self.assertGreater(max(b.minutes for b in r.blocks if b.kind == "study"), MAX_BLOCK_MIN - 1)

    def test_helpers(self):
        self.assertEqual([round5(x) for x in (0, 2, 3, 7, 8, 12)], [0, 0, 5, 5, 10, 10])
        self.assertEqual(revision_target(0), 0)
        self.assertEqual(revision_target(50), 30)
        self.assertEqual(revision_target(5000), 180)
