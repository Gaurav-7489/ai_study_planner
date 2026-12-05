from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Lower


def validate_timezone(value):
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError, KeyError):
        raise ValidationError(
            "'%(value)s' is not a valid IANA timezone (for example 'Asia/Kolkata' or 'UTC').",
            params={"value": value},
        )


class User(AbstractUser):
    """Account + student profile in a single table.

    ``role`` drives authorisation. ``timezone`` defines the student's calendar
    day: every "today" / "missed" / "reminder" calculation uses it.
    """

    class Role(models.TextChoices):
        STUDENT = "student", "Student"
        ADMIN = "admin", "Admin"

    email = models.EmailField("email address")
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.STUDENT, db_index=True)
    timezone = models.CharField(max_length=64, default="UTC", validators=[validate_timezone])
    reminders_enabled = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(Lower("email"), name="accounts_user_email_ci_unique"),
        ]

    def save(self, *args, **kwargs):
        if self.email:
            self.email = self.email.strip().lower()
        # Keep Django-admin access in sync with the application role.
        if self.is_superuser:
            self.role = self.Role.ADMIN
        self.is_staff = self.role == self.Role.ADMIN
        super().save(*args, **kwargs)

    @property
    def is_admin_role(self):
        return self.role == self.Role.ADMIN

    @property
    def zone(self):
        return ZoneInfo(self.timezone)

    def __str__(self):
        return self.email or self.username
