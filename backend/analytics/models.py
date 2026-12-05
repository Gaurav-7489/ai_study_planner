from django.conf import settings
from django.db import models


class ReminderLog(models.Model):
    """One row per (student, local date) reminder email so the command never double-sends."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reminder_logs")
    date = models.DateField()
    task_count = models.PositiveIntegerField(default=0)
    sent_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date", "-id"]
        constraints = [models.UniqueConstraint(fields=["user", "date"], name="analytics_reminder_once_per_day")]
