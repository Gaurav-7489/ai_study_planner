"""Dashboard metrics. Each metric is defined in docs/README and computed here from real rows only.

Definitions
-----------
completion_percent   completed *study* minutes (capped per topic at its estimate) / total estimated minutes x 100.
streak_days          consecutive local calendar days, ending today (or yesterday if nothing is done yet today),
                     on which at least one session was completed. Uses ``completed_at`` in the student's timezone.
weekly_hours         completed minutes per ISO week (Monday start), last ``weeks`` weeks, in hours.
quiz_trend           the student's last 20 attempts, oldest first (score %, topic, date).
mastery              each topic's mastery % (None = not attempted) with priority boost.
"""
from collections import defaultdict
from datetime import timedelta

from django.db.models import Sum

from planner.models import Exam, StudySession, Topic
from planner.timeutil import local_today
from quizzes.models import QuizAttempt, TopicMastery

S = StudySession.Status


def _local_date(user, dt):
    return dt.astimezone(user.zone).date()


def dashboard(user, weeks=8, today=None):
    today = today or local_today(user)
    topics = list(Topic.objects.filter(subject__user=user).select_related("subject"))
    completed_by_topic = dict(
        StudySession.objects.filter(user=user, status=S.COMPLETED, kind="study")
        .values_list("topic_id").annotate(m=Sum("minutes")).values_list("topic_id", "m"))
    total_est = sum(t.estimated_minutes for t in topics)
    covered = sum(min(completed_by_topic.get(t.id, 0), t.estimated_minutes) for t in topics)
    completion = round(covered * 100 / total_est, 1) if total_est else None

    done = list(StudySession.objects.filter(user=user, status=S.COMPLETED, completed_at__isnull=False).values_list("completed_at", "minutes"))
    per_day = defaultdict(int)
    for at, minutes in done:
        per_day[_local_date(user, at)] += minutes

    streak, day = 0, today
    if per_day.get(day, 0) == 0:
        day -= timedelta(days=1)
    while per_day.get(day, 0) > 0:
        streak += 1
        day -= timedelta(days=1)

    week_start = today - timedelta(days=today.weekday())
    series = []
    for i in range(weeks - 1, -1, -1):
        start = week_start - timedelta(weeks=i)
        minutes = sum(per_day.get(start + timedelta(days=d), 0) for d in range(7))
        series.append({"week_start": start.isoformat(), "hours": round(minutes / 60, 2), "minutes": minutes})

    attempts = list(QuizAttempt.objects.filter(user=user).select_related("topic").order_by("-submitted_at", "-id")[:20])[::-1]
    trend = [{"id": a.id, "date": _local_date(user, a.submitted_at).isoformat(), "score": float(a.score_percent),
              "topic": a.topic.name, "low_score": a.low_score} for a in attempts]

    mastery_rows = {m.topic_id: m for m in TopicMastery.objects.filter(user=user)}
    mastery = [{"topic_id": t.id, "topic": t.name, "subject": t.subject.name, "color": t.subject.color,
                "mastery": mastery_rows[t.id].mastery if t.id in mastery_rows else None,
                "boost": mastery_rows[t.id].priority_boost if t.id in mastery_rows else 0,
                "attempts": mastery_rows[t.id].attempts if t.id in mastery_rows else 0} for t in topics]
    mastery.sort(key=lambda r: (r["mastery"] is None, r["mastery"] if r["mastery"] is not None else 0, r["topic_id"]))

    exams = [{"subject": e.subject.name, "color": e.subject.color, "date": e.date.isoformat(), "days_remaining": (e.date - today).days}
             for e in Exam.objects.filter(subject__user=user, date__gte=today).select_related("subject").order_by("date")[:5]]

    today_sessions = StudySession.objects.filter(user=user, date=today)
    return {
        "today": today.isoformat(),
        "has_data": bool(topics),
        "completion_percent": completion,
        "covered_minutes": covered,
        "total_estimated_minutes": total_est,
        "streak_days": streak,
        "total_completed_hours": round(sum(m for _, m in done) / 60, 1),
        "weekly_hours": series,
        "quiz_trend": trend,
        "average_quiz_score": round(sum(a["score"] for a in trend) / len(trend), 1) if trend else None,
        "mastery": mastery,
        "upcoming_exams": exams,
        "today_tasks": {"total": today_sessions.count(), "completed": today_sessions.filter(status=S.COMPLETED).count()},
    }
