from django.urls import path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("quizzes", views.QuizViewSet, basename="quiz")
router.register("attempts", views.AttemptViewSet, basename="attempt")
router.register("mastery", views.MasteryViewSet, basename="mastery")
urlpatterns = [
    path("topics/<int:pk>/quiz/", views.TopicQuizView.as_view(), name="topic-quiz"),
    path("topics/<int:pk>/tip/", views.TopicTipView.as_view(), name="topic-tip"),
] + router.urls
