"""Database orchestration around the pure scheduler.

Everything here runs inside ``transaction.atomic()`` while holding a row lock on
the student, so overlapping requests (double-click, two tabs) are serialised and
every outcome is all-or-nothing.
"""
from collections import Counter
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from rest_framework.exceptions import APIException, ValidationError

from .models import Availability, BlockedDate, PlanSummary, StudySession, Subject, Topic
from .scheduler import PlanInput, SubjectInput, TopicInput, build_plan
from .timeutil import local_today

User = get_user_model()
S = StudySession.Status


class Conflict(APIException):
    status_code = 409
    default_detail = "This action conflicts with the current state of the session."
    default_code = "conflict"


def lock_user(user):
    """Row-lock the student (a real lock on PostgreSQL; SQLite serialises writers via BEGIN IMMEDIATE)."""
    return User.objects.select_for_update().get(pk=user.pk)


# ------------------------------------------------------------------ loading
def load_plan_input(user, today) -> PlanInput:
    from quizzes.models import TopicMastery

    subjects = list(Subject.objects.filter(user=user).select_related("exam"))
    topics = list(Topic.objects.filter(subject__user=user))
    completed = dict(
        StudySession.objects.filter(user=user, status=S.COMPLETED, kind=StudySession.Kind.STUDY)
        .values_list("topic_id").annotate(m=Sum("minutes")).values_list("topic_id", "m"))
    mastery = {m.topic_id: m for m in TopicMastery.objects.filter(user=user)}
    weekly = [0] * 7
    for a in Availability.objects.filter(user=user):
        weekly[a.weekday] = a.minutes

    used = Counter()
    for date_, minutes in StudySession.objects.filter(user=user, date__gte=today, status=S.COMPLETED).values_list("date", "minutes"):
        used[date_] += minutes
    # Time the student explicitly gave up today is gone as well.
    for minutes in StudySession.objects.filter(user=user, date=today, status=S.SKIPPED).values_list("minutes", flat=True):
        used[today] += minutes

    return PlanInput(
        today=today,
        subjects=[SubjectInput(s.id, s.name, getattr(getattr(s, "exam", None), "date", None)) for s in subjects],
        topics=[TopicInput(
            id=t.id, subject_id=t.subject_id, name=t.name, difficulty=t.difficulty, estimated_minutes=t.estimated_minutes,
            completed_minutes=completed.get(t.id, 0),
            mastery=mastery[t.id].mastery if t.id in mastery else None,
            boost=mastery[t.id].priority_boost if t.id in mastery else 0) for t in topics],
        weekly_minutes=weekly,
        blocked_dates=set(BlockedDate.objects.filter(user=user, date__gte=today).values_list("date", flat=True)),
        used_minutes=dict(used),
    )


# --------------------------------------------------------------- reconcile
def _reconcile_locked(user, today):
    """Mark untouched sessions from *previous local days* as missed and boost their topics.

    Idempotent: only ``planned`` sessions dated before ``today`` are affected and
    they leave that state, so a second run finds nothing to do.
    """
    from quizzes.mastery import boost_topics

    stale = list(StudySession.objects.select_for_update().filter(user=user, status=S.PLANNED, date__lt=today))
    if not stale:
        return []
    StudySession.objects.filter(pk__in=[s.pk for s in stale]).update(
        status=S.SKIPPED, skip_source=StudySession.SkipSource.EXPIRED, updated_at=timezone.now())
    boost_topics(user, [s.topic_id for s in stale])
    return stale


def reconcile_missed(user, today=None, regenerate=True):
    """Public entry point (planner page open, management command). Returns a result dict."""
    today = today or local_today(user)
    with transaction.atomic():
        lock_user(user)
        missed = _reconcile_locked(user, today)
        plan = _generate_locked(user, today) if (missed and regenerate) else None
    return {"missed_sessions": len(missed), "missed_topics": sorted({s.topic_id for s in missed}),
            "replanned": plan is not None, "plan": plan}


# ---------------------------------------------------------------- generate
def _generate_locked(user, today, now=None):
    now = now or timezone.now()
    _reconcile_locked(user, today)
    result = build_plan(load_plan_input(user, today))

    desired = Counter((b.date, b.topic_id, b.kind, b.minutes) for b in result.blocks)
    existing = list(StudySession.objects.filter(user=user, status=S.PLANNED, date__gte=today))
    keep, remove = Counter(), []
    for s in existing:  # keep identical future sessions so ids stay stable on repeat generation
        key = (s.date, s.topic_id, s.kind, s.minutes)
        if keep[key] < desired[key]:
            keep[key] += 1
        else:
            remove.append(s.pk)
    if remove:
        StudySession.objects.filter(pk__in=remove).delete()
    to_create = []
    for key, n in (desired - keep).items():
        date_, topic_id, kind, minutes = key
        to_create += [StudySession(user=user, topic_id=topic_id, date=date_, minutes=minutes, kind=kind) for _ in range(n)]
    to_create.sort(key=lambda s: (s.date, s.kind != "study", s.topic_id))
    StudySession.objects.bulk_create(to_create)

    summary = result.summary_dict()
    summary.update({"generated_for": today.isoformat(), "sessions_created": len(to_create),
                    "sessions_kept": sum(keep.values()), "sessions_removed": len(remove),
                    "changed": bool(to_create or remove)})
    ps, _ = PlanSummary.objects.get_or_create(user=user, defaults={"generated_at": now, "data": {}})
    ps.generated_at, ps.data, ps.generation_count = now, summary, ps.generation_count + 1
    ps.save()
    return {**summary, "generated_at": now.isoformat()}


def generate_plan(user, today=None, now=None):
    """Regenerate the remaining plan atomically. Completed/skipped history is never touched."""
    today = today or local_today(user, now)
    with transaction.atomic():
        lock_user(user)
        return _generate_locked(user, today, now)


# ------------------------------------------------------------ session ops
def _get_session_locked(user, session_id):
    try:
        return StudySession.objects.select_for_update().select_related("topic").get(pk=session_id, user=user)
    except StudySession.DoesNotExist:
        from rest_framework.exceptions import NotFound
        raise NotFound("Session not found.")


def complete_session(user, session_id, today=None, now=None):
    now = now or timezone.now()
    today = today or local_today(user, now)
    with transaction.atomic():
        lock_user(user)
        _reconcile_locked(user, today)  # an untouched past session is already "missed" by now
        s = _get_session_locked(user, session_id)
        if s.status == S.COMPLETED:
            return s, False  # duplicate trigger: idempotent
        if s.status == S.SKIPPED:
            raise Conflict("This session was skipped or missed, so it can no longer be completed. Generate a new plan to reschedule it.")
        if s.date > today:
            raise ValidationError({"date": ["You can only complete sessions scheduled for today."]})
        s.status, s.completed_at = S.COMPLETED, now
        s.save(update_fields=["status", "completed_at", "updated_at"])
        return s, True


def skip_session(user, session_id, today=None, now=None):
    """Explicit skip: mark skipped, boost the topic, carry the work forward by regenerating."""
    from quizzes.mastery import boost_topics

    today = today or local_today(user, now)
    with transaction.atomic():
        lock_user(user)
        _reconcile_locked(user, today)
        s = _get_session_locked(user, session_id)
        if s.status == S.SKIPPED:
            return s, None  # duplicate trigger: no second boost, no second replan
        if s.status == S.COMPLETED:
            raise Conflict("This session is already completed and cannot be skipped.")
        s.status, s.skip_source = S.SKIPPED, StudySession.SkipSource.USER
        s.save(update_fields=["status", "skip_source", "updated_at"])
        boost_topics(user, [s.topic_id])
        plan = _generate_locked(user, today, now)
        return s, plan
