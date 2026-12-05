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
