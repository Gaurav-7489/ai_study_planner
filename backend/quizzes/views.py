from django.shortcuts import get_object_or_404
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsAdminRole
from planner.models import Topic

from . import services
from .models import Question, Quiz, QuizAttempt, TopicMastery
from .serializers import (AdminQuestionSerializer, AdminQuizSerializer, AttemptDetailSerializer, AttemptSerializer,
                          MasterySerializer, QuizDetailSerializer, QuizSerializer, QuizStartSerializer, SubmitSerializer)


class QuizViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Quizzes the student may take. Answer keys are never included here."""

    def get_serializer_class(self):
        return QuizDetailSerializer if self.action == "retrieve" else QuizSerializer

    def get_queryset(self):
        qs = services.visible_quizzes(self.request.user).prefetch_related("questions")
        topic_id = self.request.query_params.get("topic")
        if topic_id and topic_id.isdigit():
            topic = Topic.objects.filter(pk=topic_id, subject__user=self.request.user).first()
            if topic is None:
                return qs.none()
            from django.db.models import Q
            qs = qs.filter(Q(owner=self.request.user, topic=topic) | Q(owner__isnull=True, topic_key=topic.name.strip().lower()))
        return qs.filter(questions__isnull=False).distinct()

    @action(detail=True, methods=["post"])
    def submit(self, request, pk=None):
        quiz = self.get_object()
        ser = SubmitSerializer(data=request.data, context={"request": request})
        ser.is_valid(raise_exception=True)
        topic = ser.validated_data["topic"]
        if quiz.owner_id is not None and quiz.topic_id != topic.id:
            return Response({"detail": "This private quiz belongs to a different topic.", "errors": {"topic": ["Wrong topic for this quiz."]}},
                            status=status.HTTP_400_BAD_REQUEST)
        if quiz.owner_id is None and quiz.topic_key != topic.name.strip().lower():
            return Response({"detail": "This quiz does not cover the selected topic.", "errors": {"topic": ["Wrong topic for this quiz."]}},
                            status=status.HTTP_400_BAD_REQUEST)
        answers = {a["question"]: a["selected"] for a in ser.validated_data["answers"]}
        attempt, mastery_row, plan = services.submit_attempt(request.user, quiz, topic, answers)
        attempt = QuizAttempt.objects.select_related("topic", "topic__subject", "quiz").prefetch_related("answers").get(pk=attempt.pk)
        return Response({
            "attempt": AttemptDetailSerializer(attempt).data,
            "mastery": {"mastery": mastery_row.mastery, "priority_boost": mastery_row.priority_boost},
            "adaptation": {
                "low_score": attempt.low_score, "threshold_percent": 60,
                "replanned": plan is not None,
                "plan": {k: plan[k] for k in ("sessions_created", "sessions_removed", "sessions_kept", "changed", "has_shortfall")} if plan else None,
                "message": ("Score below 60%: this topic was boosted and your remaining timetable was re-planned." if plan
                            else "Score below 60%: topic boosted. Generate a plan to schedule extra review." if attempt.low_score
                            else "Great work: no change to your plan was needed."),
            },
        }, status=status.HTTP_201_CREATED)


class TopicQuizView(APIView):
    """POST /topics/<id>/quiz/ : pick or generate a quiz for the topic."""

    def post(self, request, pk):
        topic = get_object_or_404(Topic.objects.select_related("subject"), pk=pk, subject__user=request.user)
        ser = QuizStartSerializer(data=request.data or {})
        ser.is_valid(raise_exception=True)
        quiz, info = services.get_or_create_quiz(request.user, topic, ser.validated_data.get("source", "auto"))
        return Response({"quiz": QuizDetailSerializer(quiz).data, "generation": info}, status=status.HTTP_200_OK)


class TopicTipView(APIView):
    def get(self, request, pk):
        topic = get_object_or_404(Topic.objects.select_related("subject"), pk=pk, subject__user=request.user)
        return Response(services.study_tip(request.user, topic))


class AttemptViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    def get_serializer_class(self):
        return AttemptDetailSerializer if self.action == "retrieve" else AttemptSerializer

    def get_queryset(self):
        qs = QuizAttempt.objects.filter(user=self.request.user).select_related("topic", "topic__subject", "quiz").prefetch_related("answers")
        topic = self.request.query_params.get("topic")
        if topic and topic.isdigit():
            qs = qs.filter(topic_id=topic)
        return qs


class MasteryViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = MasterySerializer

    def get_queryset(self):
        return TopicMastery.objects.filter(user=self.request.user).select_related("topic", "topic__subject").order_by("mastery", "id")


class AdminQuizViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAdminRole]
    serializer_class = AdminQuizSerializer
    queryset = Quiz.objects.filter(owner__isnull=True)

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user, source=Quiz.Source.BANK)


class AdminQuestionViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAdminRole]
    serializer_class = AdminQuestionSerializer

    def get_queryset(self):
        qs = Question.objects.filter(quiz__owner__isnull=True)
        quiz = self.request.query_params.get("quiz")
        return qs.filter(quiz_id=quiz) if quiz and quiz.isdigit() else qs
