from django.db import transaction
from django.db.models import Prefetch
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from accounts.permissions import IsAdminRole

from .models import Availability, BlockedDate, Exam, Subject, SubjectTemplate, TemplateTopic, Topic
from .serializers import (AvailabilityBulkItemSerializer, AvailabilitySerializer, BlockedDateSerializer,
                          ExamSerializer, SubjectSerializer, SubjectTemplateSerializer,
                          SubjectTemplateWriteSerializer, TopicSerializer)


class OwnedQuerysetMixin:
    """Every query is scoped to the signed-in student, so other students' rows are simply 404."""

    owner_lookup = "user"

    def get_queryset(self):
        return super().get_queryset().filter(**{self.owner_lookup: self.request.user})


class SubjectViewSet(OwnedQuerysetMixin, viewsets.ModelViewSet):
    queryset = Subject.objects.select_related("exam").prefetch_related("topics")
    serializer_class = SubjectSerializer

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    @action(detail=False, methods=["post"], url_path="import-template")
    def import_template(self, request):
        """Create a subject (with topics) from an admin-curated template."""
        template_id = request.data.get("template")
        template = SubjectTemplate.objects.filter(pk=template_id, is_active=True).prefetch_related("topics").first() \
            if str(template_id).isdigit() else None
        if template is None:
            return Response({"detail": "Template not found.", "errors": {"template": ["Pick an existing template."]}},
                            status=status.HTTP_400_BAD_REQUEST)
        if Subject.objects.filter(user=request.user, name__iexact=template.name).exists():
            return Response({"detail": f"You already have a subject named '{template.name}'.",
                             "errors": {"template": ["Already imported."]}}, status=status.HTTP_400_BAD_REQUEST)
        with transaction.atomic():
            subject = Subject.objects.create(user=request.user, name=template.name, color=template.color,
                                             description=template.description)
            Topic.objects.bulk_create([
                Topic(subject=subject, name=t.name, difficulty=t.difficulty, estimated_minutes=t.estimated_minutes,
                      notes=t.notes, position=t.position) for t in template.topics.all()])
        subject = self.get_queryset().get(pk=subject.pk)
        return Response(self.get_serializer(subject).data, status=status.HTTP_201_CREATED)


class TopicViewSet(OwnedQuerysetMixin, viewsets.ModelViewSet):
    queryset = Topic.objects.select_related("subject")
    serializer_class = TopicSerializer
    owner_lookup = "subject__user"

    def get_queryset(self):
        qs = super().get_queryset()
        subject = self.request.query_params.get("subject")
        if subject and subject.isdigit():
            qs = qs.filter(subject_id=subject)
        return qs


class ExamViewSet(OwnedQuerysetMixin, viewsets.ModelViewSet):
    queryset = Exam.objects.select_related("subject")
    serializer_class = ExamSerializer
    owner_lookup = "subject__user"


class AvailabilityViewSet(OwnedQuerysetMixin, viewsets.ModelViewSet):
    queryset = Availability.objects.all()
    serializer_class = AvailabilitySerializer

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    @action(detail=False, methods=["put"])
    def bulk(self, request):
        """Replace the whole weekly pattern in one call: ``[{"weekday": 0, "minutes": 120}, ...]``."""
        if not isinstance(request.data, list):
            return Response({"detail": "Send a list of {weekday, minutes} objects."}, status=status.HTTP_400_BAD_REQUEST)
        ser = AvailabilityBulkItemSerializer(data=request.data, many=True)
        ser.is_valid(raise_exception=True)
        weekdays = [i["weekday"] for i in ser.validated_data]
        if len(weekdays) != len(set(weekdays)):
            return Response({"detail": "Each weekday may appear only once."}, status=status.HTTP_400_BAD_REQUEST)
        with transaction.atomic():
            for item in ser.validated_data:
                Availability.objects.update_or_create(user=request.user, weekday=item["weekday"],
                                                      defaults={"minutes": item["minutes"]})
        rows = Availability.objects.filter(user=request.user)
        return Response(AvailabilitySerializer(rows, many=True, context={"request": request}).data)


class BlockedDateViewSet(OwnedQuerysetMixin, viewsets.ModelViewSet):
    queryset = BlockedDate.objects.all()
    serializer_class = BlockedDateSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        p = self.request.query_params
        if p.get("date_from"):
            qs = qs.filter(date__gte=p["date_from"])
        if p.get("date_to"):
            qs = qs.filter(date__lte=p["date_to"])
        return qs

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class TemplateCatalogViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Read-only catalogue of active templates for students."""

    queryset = SubjectTemplate.objects.filter(is_active=True).prefetch_related("topics")
    serializer_class = SubjectTemplateSerializer


class AdminTemplateViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAdminRole]
    queryset = SubjectTemplate.objects.prefetch_related("topics")
    serializer_class = SubjectTemplateWriteSerializer

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)
