from datetime import date

from planner.models import Exam, Subject, Topic
from accounts.tests import auth_client, make_user  # noqa: F401  (re-exported for planner tests)


def make_subject(user, name="Maths", exam=None, topics=(("Algebra", 3, 60),), **kw):
    subject = Subject.objects.create(user=user, name=name, **kw)
    for i, (tname, diff, minutes) in enumerate(topics):
        Topic.objects.create(subject=subject, name=tname, difficulty=diff, estimated_minutes=minutes, position=i)
    if exam:
        Exam.objects.create(subject=subject, date=exam if isinstance(exam, date) else date.fromisoformat(exam))
    return subject
