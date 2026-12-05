from django.contrib import admin

from .models import AttemptAnswer, Question, Quiz, QuizAttempt, TopicMastery


class QuestionInline(admin.StackedInline):
    model = Question
    extra = 1


@admin.register(Quiz)
class QuizAdmin(admin.ModelAdmin):
    list_display = ("title", "topic_key", "source", "owner", "is_active")
    list_filter = ("source", "is_active")
    search_fields = ("title", "topic_key")
    inlines = [QuestionInline]


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    list_display = ("text", "quiz", "correct_index")
    search_fields = ("text",)


admin.site.register([QuizAttempt, AttemptAnswer, TopicMastery])
