from django.contrib import admin

from .models import (Availability, BlockedDate, Exam, PlanSummary, StudySession, Subject, SubjectTemplate,
                     TemplateTopic, Topic)


class TemplateTopicInline(admin.TabularInline):
    model = TemplateTopic
    extra = 1


@admin.register(SubjectTemplate)
class SubjectTemplateAdmin(admin.ModelAdmin):
    list_display = ("name", "is_active", "created_by", "created_at")
    list_filter = ("is_active",)
    search_fields = ("name",)
    inlines = [TemplateTopicInline]


class TopicInline(admin.TabularInline):
    model = Topic
    extra = 0


@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    list_display = ("name", "user", "created_at")
    search_fields = ("name", "user__email")
    inlines = [TopicInline]


admin.site.register([Exam, Availability, BlockedDate, PlanSummary])


@admin.register(StudySession)
class StudySessionAdmin(admin.ModelAdmin):
    list_display = ("user", "topic", "date", "minutes", "kind", "status")
    list_filter = ("status", "kind")
    date_hierarchy = "date"
