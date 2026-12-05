"""Planner domain models.

Relationship overview (all student data hangs off ``User``)::

    User 1─* Subject 1─* Topic
    Subject 1─0..1 Exam
    User 1─* Availability (one row per weekday)
    User 1─* BlockedDate
    User 1─* StudySession *─1 Topic
    User 1─0..1 PlanSummary
    SubjectTemplate 1─* TemplateTopic   (admin-managed catalogue students can import)
"""
from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower


class Subject(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="subjects")
    name = models.CharField(max_length=120)
    color = models.CharField(max_length=7, default="#4f46e5",
                             validators=[RegexValidator(r"^#[0-9a-fA-F]{6}$", "Use a hex colour like #4f46e5.")])
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name", "id"]
        constraints = [
            models.UniqueConstraint(Lower("name"), "user", name="planner_subject_unique_name_per_user"),
        ]

    def __str__(self):
        return self.name


class Topic(models.Model):
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, related_name="topics")
    name = models.CharField(max_length=160)
    difficulty = models.PositiveSmallIntegerField(default=3, validators=[MinValueValidator(1), MaxValueValidator(5)])
    estimated_minutes = models.PositiveIntegerField(default=60, validators=[MinValueValidator(5), MaxValueValidator(6000)])
    notes = models.TextField(blank=True, help_text="Syllabus notes. Lines like 'Term: definition' feed offline quizzes.")
    position = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["subject_id", "position", "id"]
        constraints = [
            models.UniqueConstraint(Lower("name"), "subject", name="planner_topic_unique_name_per_subject"),
            models.CheckConstraint(condition=Q(difficulty__gte=1, difficulty__lte=5), name="planner_topic_difficulty_1_5"),
            models.CheckConstraint(condition=Q(estimated_minutes__gte=5), name="planner_topic_minutes_min_5"),
        ]

    def __str__(self):
        return f"{self.subject.name}: {self.name}"


class Exam(models.Model):
    subject = models.OneToOneField(Subject, on_delete=models.CASCADE, related_name="exam")
    date = models.DateField(db_index=True)
    notes = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["date", "id"]

    def __str__(self):
        return f"{self.subject.name} exam on {self.date}"


class Availability(models.Model):
    """Minutes the student can study on a weekday (0 = Monday ... 6 = Sunday)."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="availability")
    weekday = models.PositiveSmallIntegerField(validators=[MaxValueValidator(6)])
    minutes = models.PositiveIntegerField(default=0, validators=[MaxValueValidator(1440)])

    class Meta:
        ordering = ["weekday"]
        verbose_name_plural = "availability"
        constraints = [
            models.UniqueConstraint(fields=["user", "weekday"], name="planner_availability_one_per_weekday"),
            models.CheckConstraint(condition=Q(weekday__gte=0, weekday__lte=6), name="planner_availability_weekday_0_6"),
            models.CheckConstraint(condition=Q(minutes__lte=1440), name="planner_availability_max_24h"),
        ]


class BlockedDate(models.Model):
    """A specific date on which the student cannot study (holiday, travel...)."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="blocked_dates")
    date = models.DateField()
    reason = models.CharField(max_length=120, blank=True)

    class Meta:
        ordering = ["date"]
        constraints = [models.UniqueConstraint(fields=["user", "date"], name="planner_blocked_date_unique")]


class StudySession(models.Model):
    class Status(models.TextChoices):
        PLANNED = "planned", "Planned"
        COMPLETED = "completed", "Completed"
        SKIPPED = "skipped", "Skipped"

    class Kind(models.TextChoices):
        STUDY = "study", "Study"
        REVISION = "revision", "Revision"

    class SkipSource(models.TextChoices):
        NONE = "", "n/a"
        USER = "user", "Skipped by student"
        EXPIRED = "expired", "Missed (day passed untouched)"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="study_sessions")
    topic = models.ForeignKey(Topic, on_delete=models.CASCADE, related_name="sessions")
    date = models.DateField()
    minutes = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.STUDY)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PLANNED)
    skip_source = models.CharField(max_length=10, choices=SkipSource.choices, blank=True, default="")
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["date", "id"]
        indexes = [
            models.Index(fields=["user", "date"], name="session_user_date_idx"),
            models.Index(fields=["user", "status", "date"], name="session_user_status_date_idx"),
            models.Index(fields=["topic", "status"], name="session_topic_status_idx"),
        ]
        constraints = [models.CheckConstraint(condition=Q(minutes__gte=1), name="planner_session_minutes_positive")]


class PlanSummary(models.Model):
    """Result of the latest plan generation, including any shortfall breakdown."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="plan_summary")
    generated_at = models.DateTimeField()
    generation_count = models.PositiveIntegerField(default=0)
    data = models.JSONField(default=dict)

    class Meta:
        verbose_name_plural = "plan summaries"


class SubjectTemplate(models.Model):
    """Admin-curated syllabus a student can import in one click."""

    name = models.CharField(max_length=120, unique=True)
    description = models.TextField(blank=True)
    color = models.CharField(max_length=7, default="#0ea5e9")
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class TemplateTopic(models.Model):
    template = models.ForeignKey(SubjectTemplate, on_delete=models.CASCADE, related_name="topics")
    name = models.CharField(max_length=160)
    difficulty = models.PositiveSmallIntegerField(default=3, validators=[MinValueValidator(1), MaxValueValidator(5)])
    estimated_minutes = models.PositiveIntegerField(default=60, validators=[MinValueValidator(5), MaxValueValidator(6000)])
    notes = models.TextField(blank=True)
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["template_id", "position", "id"]
        constraints = [models.UniqueConstraint(Lower("name"), "template", name="planner_template_topic_unique")]

    def __str__(self):
        return f"{self.template.name}: {self.name}"
