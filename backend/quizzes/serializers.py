from rest_framework import serializers

from planner.serializers import OwnedPrimaryKeyField
from planner.models import Topic

from .models import AttemptAnswer, Question, Quiz, QuizAttempt, TopicMastery


class PublicQuestionSerializer(serializers.ModelSerializer):
    """What a student sees *before* submitting: no answer key, no explanation."""

    class Meta:
        model = Question
        fields = ["id", "text", "choices"]


class QuizSerializer(serializers.ModelSerializer):
    question_count = serializers.IntegerField(source="questions.count", read_only=True)

    class Meta:
        model = Quiz
        fields = ["id", "title", "topic_key", "source", "question_count", "created_at"]


class QuizDetailSerializer(QuizSerializer):
    questions = PublicQuestionSerializer(many=True, read_only=True)

    class Meta(QuizSerializer.Meta):
        fields = QuizSerializer.Meta.fields + ["questions"]


class QuizStartSerializer(serializers.Serializer):
    source = serializers.ChoiceField(choices=["auto", "bank", "ai", "rules"], default="auto", required=False)


class AnswerItemSerializer(serializers.Serializer):
    question = serializers.IntegerField()
    selected = serializers.IntegerField(min_value=0, allow_null=True)


class SubmitSerializer(serializers.Serializer):
    topic = OwnedPrimaryKeyField(Topic, owner_path="subject__user")
    answers = AnswerItemSerializer(many=True)

    def validate_answers(self, items):
        ids = [i["question"] for i in items]
        if len(ids) != len(set(ids)):
            raise serializers.ValidationError("Each question may be answered only once.")
        return items


class AttemptAnswerSerializer(serializers.ModelSerializer):
    class Meta:
        model = AttemptAnswer
        fields = ["question", "question_text", "choices", "selected_index", "correct_index", "explanation", "is_correct"]


class AttemptSerializer(serializers.ModelSerializer):
    topic_name = serializers.CharField(source="topic.name", read_only=True)
    subject_name = serializers.CharField(source="topic.subject.name", read_only=True)
    quiz_title = serializers.CharField(source="quiz.title", read_only=True, default="(deleted quiz)")
    score_percent = serializers.FloatField(read_only=True)

    class Meta:
        model = QuizAttempt
        fields = ["id", "quiz", "quiz_title", "topic", "topic_name", "subject_name", "total_questions", "correct_count",
                  "score_percent", "low_score", "submitted_at"]


class AttemptDetailSerializer(AttemptSerializer):
    answers = AttemptAnswerSerializer(many=True, read_only=True)

    class Meta(AttemptSerializer.Meta):
        fields = AttemptSerializer.Meta.fields + ["answers"]


class MasterySerializer(serializers.ModelSerializer):
    topic_name = serializers.CharField(source="topic.name", read_only=True)
    subject_name = serializers.CharField(source="topic.subject.name", read_only=True)
    subject_color = serializers.CharField(source="topic.subject.color", read_only=True)

    class Meta:
        model = TopicMastery
        fields = ["id", "topic", "topic_name", "subject_name", "subject_color", "mastery", "priority_boost", "attempts",
                  "last_score", "last_attempt_at"]


# ---- admin ---------------------------------------------------------------
class AdminQuestionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Question
        fields = ["id", "quiz", "text", "choices", "correct_index", "explanation", "position"]

    def validate_quiz(self, quiz):
        if quiz.owner_id is not None:
            raise serializers.ValidationError("Questions can only be added to shared question-bank quizzes.")
        return quiz

    def validate(self, attrs):
        data = {"choices": None, "correct_index": None}
        if self.instance:
            data = {"choices": self.instance.choices, "correct_index": self.instance.correct_index}
        data.update({k: v for k, v in attrs.items() if k in data})
        probe = Question(**data)
        from django.core.exceptions import ValidationError as DjangoValidationError
        try:
            probe.clean()
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.message_dict)
        return attrs


class AdminQuizSerializer(serializers.ModelSerializer):
    question_count = serializers.IntegerField(source="questions.count", read_only=True)

    class Meta:
        model = Quiz
        fields = ["id", "title", "topic_key", "is_active", "question_count", "created_at"]

    def validate_topic_key(self, value):
        value = value.strip().lower()
        if not value:
            raise serializers.ValidationError("Enter the topic name this quiz covers, e.g. 'binary trees'.")
        return value
