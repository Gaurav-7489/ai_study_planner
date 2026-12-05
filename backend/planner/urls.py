from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("subjects", views.SubjectViewSet, basename="subject")
router.register("topics", views.TopicViewSet, basename="topic")
router.register("exams", views.ExamViewSet, basename="exam")
router.register("availability", views.AvailabilityViewSet, basename="availability")
router.register("blocked-dates", views.BlockedDateViewSet, basename="blocked-date")
router.register("templates", views.TemplateCatalogViewSet, basename="template")
urlpatterns = router.urls
