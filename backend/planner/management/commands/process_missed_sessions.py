from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

from planner import planning
from planner.timeutil import local_today


class Command(BaseCommand):
    help = (
        "Mark planned sessions from a previous *local* day as missed, boost their topics and regenerate the "
        "remaining plan. Idempotent: running it twice in a row changes nothing the second time. "
        "Schedule it hourly (see README) so it is correct around every timezone's midnight."
    )

    def add_arguments(self, parser):
        parser.add_argument("--user", help="Only this student's email.")

    def handle(self, *args, **opts):
        User = get_user_model()
        users = User.objects.filter(is_active=True, role="student")
        if opts["user"]:
            users = users.filter(email__iexact=opts["user"])
        processed = missed_total = 0
        for user in users.iterator():
            result = planning.reconcile_missed(user, today=local_today(user))
            processed += 1
            missed_total += result["missed_sessions"]
            if result["missed_sessions"]:
                self.stdout.write(f"{user.email}: {result['missed_sessions']} missed session(s) carried forward; plan regenerated.")
        self.stdout.write(self.style.SUCCESS(f"Checked {processed} student(s); {missed_total} missed session(s) processed."))
