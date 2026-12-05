from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class TopicMastery(models.Model):
    """Per-student mastery and scheduling priority of one topic.

    * ``mastery`` (0-100) is an exponentially weighted average of quiz scores
      (``None`` until the first attempt).
    * ``priority_boost`` (0-5) is raised by low quiz scores and missed/skipped
      sessions and lowered by strong scores. The scheduler turns it into extra
      priority *and* extra review minutes.
    """

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="mastery")
    topic = models.ForeignKey("planner.Topic", on_delete=models.CASCADE, related_name="mastery")
    mastery = models.FloatField(null=True, blank=True, validators=[MinValueValidator(0), MaxValueValidator(100)])
    priority_boost = models.PositiveSmallIntegerField(default=0, validators=[MaxValueValidator(5)])
    attempts = models.PositiveIntegerField(default=0)
    last_score = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    last_attempt_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "topic mastery"
        constraints = [
            models.UniqueConstraint(fields=["user", "topic"], name="quizzes_mastery_one_per_user_topic"),
            models.CheckConstraint(condition=models.Q(priority_boost__lte=5), name="quizzes_mastery_boost_max_5"),
        ]
        indexes = [models.Index(fields=["user", "priority_boost"], name="mastery_user_boost_idx")]


class Quiz(models.Model):
    """A set of multiple-choice questions about one topic.

    * ``owner IS NULL``  -> shared question bank quiz (admin-authored or seeded). It is offered to every
      student whose topic name matches ``topic_key`` (case-insensitive).
    * ``owner`` set       -> private quiz generated for one student (AI or rule-based), tied to ``topic``.
    """

    class Source(models.TextChoices):
        BANK = "bank", "Question bank"
        AI = "ai", "AI generated"
        RULES = "rules", "Rule-based (offline)"

    title = models.CharField(max_length=200)
    topic_key = models.CharField(max_length=160, db_index=True, help_text="Lower-case topic name this quiz covers.")
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.CASCADE, related_name="private_quizzes")
    topic = models.ForeignKey("planner.Topic", null=True, blank=True, on_delete=models.CASCADE, related_name="private_quizzes")
    source = models.CharField(max_length=10, choices=Source.choices, default=Source.BANK)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "id"]
        verbose_name_plural = "quizzes"
        indexes = [models.Index(fields=["topic_key", "is_active"], name="quiz_key_active_idx"),
                   models.Index(fields=["owner", "topic"], name="quiz_owner_topic_idx")]

    def save(self, *args, **kwargs):
        self.topic_key = (self.topic_key or "").strip().lower()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.title


class Question(models.Model):
    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name="questions")
    text = models.CharField(max_length=500)
    choices = models.JSONField(help_text="List of 2-6 answer strings.")
    correct_index = models.PositiveSmallIntegerField()
    explanation = models.CharField(max_length=500, blank=True)
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["quiz_id", "position", "id"]

    def clean(self):
        from django.core.exceptions import ValidationError
        if not isinstance(self.choices, list) or not 2 <= len(self.choices) <= 6 \
                or not all(isinstance(c, str) and c.strip() for c in self.choices):
            raise ValidationError({"choices": "Provide between 2 and 6 non-empty text choices."})
        if len({c.strip().lower() for c in self.choices}) != len(self.choices):
            raise ValidationError({"choices": "Choices must be different from each other."})
        if not 0 <= self.correct_index < len(self.choices):
            raise ValidationError({"correct_index": "correct_index must point to one of the choices."})

    def __str__(self):
        return self.text[:60]


class QuizAttempt(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="quiz_attempts")
    quiz = models.ForeignKey(Quiz, null=True, on_delete=models.SET_NULL, related_name="attempts")
    topic = models.ForeignKey("planner.Topic", on_delete=models.CASCADE, related_name="attempts")
    total_questions = models.PositiveIntegerField()
    correct_count = models.PositiveIntegerField()
    score_percent = models.DecimalField(max_digits=5, decimal_places=2)
    low_score = models.BooleanField(default=False)
    submitted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-submitted_at", "-id"]
        indexes = [models.Index(fields=["user", "-submitted_at"], name="attempt_user_time_idx"),
                   models.Index(fields=["user", "topic"], name="attempt_user_topic_idx")]
        constraints = [models.CheckConstraint(condition=models.Q(correct_count__lte=models.F("total_questions")),
                                              name="quizzes_attempt_correct_lte_total")]


class AttemptAnswer(models.Model):
    """One answered question. Question text/answer are snapshotted so history survives later edits."""

    attempt = models.ForeignKey(QuizAttempt, on_delete=models.CASCADE, related_name="answers")
    question = models.ForeignKey(Question, null=True, on_delete=models.SET_NULL, related_name="+")
    question_text = models.CharField(max_length=500)
    choices = models.JSONField()
    selected_index = models.PositiveSmallIntegerField(null=True, blank=True)
    correct_index = models.PositiveSmallIntegerField()
    explanation = models.CharField(max_length=500, blank=True)
    is_correct = models.BooleanField()

    class Meta:
        ordering = ["id"]
