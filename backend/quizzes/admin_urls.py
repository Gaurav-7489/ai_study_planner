from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("quizzes", views.AdminQuizViewSet, basename="admin-quizzes")
router.register("questions", views.AdminQuestionViewSet, basename="admin-questions")
urlpatterns = router.urls
