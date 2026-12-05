from datetime import date

from django.db import transaction
from rest_framework import serializers

from .models import (Availability, BlockedDate, Exam, StudySession, Subject, SubjectTemplate, TemplateTopic, Topic)
from .timeutil import local_today


class OwnedPrimaryKeyField(serializers.PrimaryKeyRelatedField):
    """Related-ID field restricted to the current student's own rows.

    Another student's ID is reported exactly like a missing one, so IDs of
    other accounts cannot be probed.
    """

    def __init__(self, model, owner_path="user", **kwargs):
        self._model, self._owner_path = model, owner_path
        super().__init__(queryset=model.objects.all(), **kwargs)
        self.error_messages["does_not_exist"] = "This %s does not exist or is not yours." % model._meta.verbose_name

    def get_queryset(self):
        request = self.context.get("request")
        if request is None or not request.user.is_authenticated:
            return self._model.objects.none()
        return self._model.objects.filter(**{self._owner_path: request.user})


class ExamSerializer(serializers.ModelSerializer):
    subject = OwnedPrimaryKeyField(Subject)
    days_remaining = serializers.SerializerMethodField()

    class Meta:
        model = Exam
        fields = ["id", "subject", "date", "notes", "days_remaining"]

    def get_days_remaining(self, obj):
        """Whole calendar days from the student's local today to the exam date."""
        return (obj.date - local_today(self.context["request"].user)).days

    def validate_subject(self, subject):
        if self.instance is None and Exam.objects.filter(subject=subject).exists():
            raise serializers.ValidationError("This subject already has an exam date. Edit or delete it instead.")
        if self.instance is not None and subject.pk != self.instance.subject_id:
            raise serializers.ValidationError("An exam cannot be moved to a different subject.")
        return subject

    def validate_date(self, value):
        today = local_today(self.context["request"].user)
        unchanged = self.instance is not None and self.instance.date == value
        if value < today and not unchanged:
            raise serializers.ValidationError(f"The exam date cannot be in the past (today is {today.isoformat()} in your timezone).")
        return value


class TopicSerializer(serializers.ModelSerializer):
    subject = OwnedPrimaryKeyField(Subject, owner_path="user")

    class Meta:
        model = Topic
        fields = ["id", "subject", "name", "difficulty", "estimated_minutes", "notes", "position"]

    def validate_subject(self, subject):
        if self.instance is not None and subject.pk != self.instance.subject_id:
            raise serializers.ValidationError("A topic cannot be moved to another subject.")
        return subject

    def validate(self, attrs):
        subject = attrs.get("subject") or (self.instance.subject if self.instance else None)
        name = attrs.get("name", self.instance.name if self.instance else None)
        if subject and name:
            clash = Topic.objects.filter(subject=subject, name__iexact=name)
            if self.instance:
                clash = clash.exclude(pk=self.instance.pk)
            if clash.exists():
                raise serializers.ValidationError({"name": "This subject already has a topic with that name."})
        return attrs


class TopicBriefSerializer(serializers.ModelSerializer):
    class Meta:
        model = Topic
        fields = ["id", "name", "difficulty", "estimated_minutes", "notes", "position"]


class SubjectSerializer(serializers.ModelSerializer):
    topics = TopicBriefSerializer(many=True, read_only=True)
    exam = serializers.SerializerMethodField()
    total_minutes = serializers.SerializerMethodField()

    class Meta:
        model = Subject
        fields = ["id", "name", "color", "description", "topics", "exam", "total_minutes", "created_at"]
        read_only_fields = ["id", "created_at"]

    def get_exam(self, obj):
        exam = getattr(obj, "exam", None)
        return ExamSerializer(exam, context=self.context).data if exam else None

    def get_total_minutes(self, obj):
        return sum(t.estimated_minutes for t in obj.topics.all())

    def validate_name(self, value):
        value = value.strip()
        qs = Subject.objects.filter(user=self.context["request"].user, name__iexact=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("You already have a subject with this name.")
        return value


class AvailabilitySerializer(serializers.ModelSerializer):
    weekday_name = serializers.SerializerMethodField()

    class Meta:
        model = Availability
        fields = ["id", "weekday", "weekday_name", "minutes"]

    def get_weekday_name(self, obj):
        return ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"][obj.weekday]

    def validate_weekday(self, value):
        if not 0 <= value <= 6:
            raise serializers.ValidationError("Weekday must be 0 (Monday) to 6 (Sunday).")
        user = self.context["request"].user
        qs = Availability.objects.filter(user=user, weekday=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("Availability for this weekday already exists. Update it instead.")
        return value

    def validate_minutes(self, value):
        if value > 1440:
            raise serializers.ValidationError("A day has only 1440 minutes.")
        return value


class AvailabilityBulkItemSerializer(serializers.Serializer):
    weekday = serializers.IntegerField(min_value=0, max_value=6)
    minutes = serializers.IntegerField(min_value=0, max_value=1440)


class BlockedDateSerializer(serializers.ModelSerializer):
    class Meta:
        model = BlockedDate
        fields = ["id", "date", "reason"]

    def validate_date(self, value):
        user = self.context["request"].user
        qs = BlockedDate.objects.filter(user=user, date=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("This date is already blocked.")
        return value


class TemplateTopicSerializer(serializers.ModelSerializer):
    class Meta:
        model = TemplateTopic
        fields = ["id", "name", "difficulty", "estimated_minutes", "notes", "position"]


class SubjectTemplateSerializer(serializers.ModelSerializer):
    """Read view for students (and admins)."""

    topics = TemplateTopicSerializer(many=True, read_only=True)

    class Meta:
        model = SubjectTemplate
        fields = ["id", "name", "description", "color", "is_active", "topics"]


class SubjectTemplateWriteSerializer(SubjectTemplateSerializer):
    """Admin write view: topics are replaced wholesale when supplied."""

    topics = TemplateTopicSerializer(many=True, required=False)

    def validate_topics(self, topics):
        names = [t["name"].strip().lower() for t in topics]
        if len(names) != len(set(names)):
            raise serializers.ValidationError("Topic names must be unique within a template.")
        return topics

    @transaction.atomic
    def create(self, validated_data):
        topics = validated_data.pop("topics", [])
        template = SubjectTemplate.objects.create(**validated_data)
        TemplateTopic.objects.bulk_create([TemplateTopic(**{**t, "template": template, "position": i}) for i, t in enumerate(topics)])
        return template

    @transaction.atomic
    def update(self, instance, validated_data):
        topics = validated_data.pop("topics", None)
        for k, v in validated_data.items():
            setattr(instance, k, v)
        instance.save()
        if topics is not None:
            instance.topics.all().delete()
            TemplateTopic.objects.bulk_create([TemplateTopic(**{**t, "template": instance, "position": i}) for i, t in enumerate(topics)])
        return instance


class StudySessionSerializer(serializers.ModelSerializer):
    topic_name = serializers.CharField(source="topic.name", read_only=True)
    subject_id = serializers.IntegerField(source="topic.subject_id", read_only=True)
    subject_name = serializers.CharField(source="topic.subject.name", read_only=True)
    subject_color = serializers.CharField(source="topic.subject.color", read_only=True)

    class Meta:
        model = StudySession
        fields = ["id", "topic", "topic_name", "subject_id", "subject_name", "subject_color", "date", "minutes",
                  "kind", "status", "skip_source", "completed_at"]
        read_only_fields = fields
