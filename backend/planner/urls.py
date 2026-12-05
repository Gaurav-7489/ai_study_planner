from django.urls import path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("subjects", views.SubjectViewSet, basename="subject")
router.register("topics", views.TopicViewSet, basename="topic")
router.register("exams", views.ExamViewSet, basename="exam")
router.register("availability", views.AvailabilityViewSet, basename="availability")
router.register("blocked-dates", views.BlockedDateViewSet, basename="blocked-date")
router.register("sessions", views.StudySessionViewSet, basename="session")
router.register("templates", views.TemplateCatalogViewSet, basename="template")
urlpatterns = [
    path("plan/generate/", views.PlanGenerateView.as_view(), name="plan-generate"),
    path("plan/summary/", views.PlanSummaryView.as_view(), name="plan-summary"),
    path("plan/today/", views.PlanTodayView.as_view(), name="plan-today"),
] + router.urls
