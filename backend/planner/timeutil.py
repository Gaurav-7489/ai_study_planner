"""Calendar helpers. Every "day" in the app is a day in the *student's* timezone."""
from datetime import date, datetime

from django.utils import timezone


def local_now(user, now=None):
    now = now or timezone.now()
    return now.astimezone(user.zone)


def local_today(user, now=None) -> date:
    """The student's current calendar date (``now`` may be injected for tests)."""
    return local_now(user, now).date()


def parse_date(value):
    return value if isinstance(value, date) and not isinstance(value, datetime) else date.fromisoformat(value)
