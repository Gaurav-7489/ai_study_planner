"""Mastery and priority-boost bookkeeping (no planner imports, so no import cycle)."""
from decimal import Decimal

from django.utils import timezone

from planner.scheduler import MAX_BOOST

from .models import TopicMastery

LOW_SCORE_THRESHOLD = 60   # strictly below this triggers adaptation; exactly 60 does not
STRONG_SCORE = 80          # at or above this, one boost level is released
MASTERY_NEW_WEIGHT = 0.6   # mastery = 0.6 * latest + 0.4 * previous


def is_low_score(correct: int, total: int) -> bool:
    """Exact integer comparison: ``correct / total * 100 < 60`` (so 3/5 = 60% is *not* low)."""
    return correct * 100 < LOW_SCORE_THRESHOLD * total


def get_or_create_locked(user, topic_id):
    obj, _ = TopicMastery.objects.select_for_update().get_or_create(user=user, topic_id=topic_id)
    return obj


def boost_topics(user, topic_ids, amount=1):
    """Raise priority of each distinct topic by ``amount`` (capped at MAX_BOOST)."""
    for topic_id in sorted(set(topic_ids)):
        m = get_or_create_locked(user, topic_id)
        m.priority_boost = min(MAX_BOOST, m.priority_boost + amount)
        m.save(update_fields=["priority_boost", "updated_at"])


def record_quiz_result(user, topic_id, correct, total, now=None):
    """Update mastery + boost after a quiz. Returns (mastery_row, low_score_flag)."""
    now = now or timezone.now()
    score = Decimal(correct * 100) / Decimal(total)
    m = get_or_create_locked(user, topic_id)
    latest = float(score)
    m.mastery = round(latest if m.mastery is None else MASTERY_NEW_WEIGHT * latest + (1 - MASTERY_NEW_WEIGHT) * m.mastery, 1)
    low = is_low_score(correct, total)
    if low:
        m.priority_boost = min(MAX_BOOST, m.priority_boost + 1)
    elif correct * 100 >= STRONG_SCORE * total and m.priority_boost > 0:
        m.priority_boost -= 1
    m.attempts += 1
    m.last_score = score.quantize(Decimal("0.01"))
    m.last_attempt_at = now
    m.save()
    return m, low
