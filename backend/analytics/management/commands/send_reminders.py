from datetime import date

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.mail import send_mail
from django.core.management.base import BaseCommand

from analytics.models import ReminderLog
from planner.models import StudySession
from planner.timeutil import local_today


def fmt(m):
    h, r = divmod(m, 60)
    return f"{h}h {r:02d}m" if h else f"{r}m"


class Command(BaseCommand):
    help = (
        "Email each student the study tasks planned for *their own local day*. Idempotent per student per local "
        "date (use --force to resend). Uses Django's EMAIL_BACKEND: the console backend in development."
    )

    def add_arguments(self, parser):
        parser.add_argument("--user", help="Only this student's email.")
        parser.add_argument("--date", help="Override the local date (YYYY-MM-DD), e.g. for demos.")
        parser.add_argument("--force", action="store_true", help="Send even if a reminder was already sent for that date.")

    def handle(self, *args, **opts):
        User = get_user_model()
        users = User.objects.filter(is_active=True, role="student", reminders_enabled=True).exclude(email="")
        if opts["user"]:
            users = users.filter(email__iexact=opts["user"])
        sent = skipped = 0
        for user in users.iterator():
            day = date.fromisoformat(opts["date"]) if opts["date"] else local_today(user)
            tasks = list(StudySession.objects.filter(user=user, date=day, status="planned").select_related("topic", "topic__subject").order_by("kind", "id"))
            if not tasks:
                skipped += 1
                continue
            if not opts["force"] and ReminderLog.objects.filter(user=user, date=day).exists():
                skipped += 1
                continue
            lines = [f"  • {t.topic.subject.name}: {t.topic.name} - {fmt(t.minutes)}{' (revision)' if t.kind == 'revision' else ''}" for t in tasks]
            name = user.first_name or "there"
            body = (f"Hi {name},\n\nHere is your study plan for {day:%A, %d %B %Y}:\n\n" + "\n".join(lines)
                    + f"\n\nTotal: {fmt(sum(t.minutes for t in tasks))}. Good luck!\n\n- AI Study Planner")
            send_mail(f"Your study plan for {day:%d %b}", body, settings.DEFAULT_FROM_EMAIL, [user.email])
            ReminderLog.objects.update_or_create(user=user, date=day, defaults={"task_count": len(tasks)})
            sent += 1
        self.stdout.write(self.style.SUCCESS(f"Reminders sent: {sent}; skipped (no tasks or already sent): {skipped}."))
