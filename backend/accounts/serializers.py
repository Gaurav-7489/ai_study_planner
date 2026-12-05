from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Q
from rest_framework import serializers
from rest_framework_simplejwt.exceptions import AuthenticationFailed
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from .models import validate_timezone

User = get_user_model()


class UserSerializer(serializers.ModelSerializer):
    """Read-only view of a user, safe to embed in auth responses."""

    full_name = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "email", "first_name", "last_name", "full_name", "role", "timezone",
                  "reminders_enabled", "date_joined"]
        read_only_fields = fields

    def get_full_name(self, obj):
        return obj.get_full_name() or obj.email


class RegisterSerializer(serializers.Serializer):
    """Public registration. The role is *never* accepted from the client."""

    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    first_name = serializers.CharField(max_length=60, required=False, allow_blank=True, default="")
    last_name = serializers.CharField(max_length=60, required=False, allow_blank=True, default="")
    timezone = serializers.CharField(max_length=64, required=False, default="UTC", validators=[validate_timezone])

    def validate_email(self, value):
        value = value.strip().lower()
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("An account with this email already exists. Try signing in instead.")
        return value

    def validate_password(self, value):
        try:
            validate_password(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(list(exc.messages))
        return value

    def validate(self, attrs):
        # Second pass with the user's own attributes (rejects "password == email").
        candidate = User(email=attrs["email"], username=attrs["email"], first_name=attrs.get("first_name", ""))
        try:
            validate_password(attrs["password"], candidate)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"password": list(exc.messages)})
        return attrs

    def create(self, validated_data):
        return User.objects.create_user(
            username=validated_data["email"],
            email=validated_data["email"],
            password=validated_data["password"],
            first_name=validated_data.get("first_name", ""),
            last_name=validated_data.get("last_name", ""),
            timezone=validated_data.get("timezone", "UTC"),
            role=User.Role.STUDENT,
        )


class LoginSerializer(TokenObtainPairSerializer):
    """Accepts ``email`` (or a username) + ``password``; returns tokens + user."""

    username_field = "email"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["email"] = serializers.CharField(write_only=True)
        self.fields.pop("username", None)

    def validate(self, attrs):
        identifier = attrs["email"].strip()
        user = User.objects.filter(Q(email__iexact=identifier) | Q(username__iexact=identifier)).first()
        if user is None or not user.check_password(attrs["password"]) or not user.is_active:
            raise AuthenticationFailed("Incorrect email or password.", "no_active_account")
        refresh = self.get_token(user)
        from django.contrib.auth.models import update_last_login
        update_last_login(None, user)
        return {"refresh": str(refresh), "access": str(refresh.access_token), "user": UserSerializer(user).data}


class ProfileSerializer(serializers.ModelSerializer):
    """Self-service profile. Role / active flags are intentionally read-only."""

    class Meta:
        model = User
        fields = ["id", "email", "first_name", "last_name", "role", "timezone", "reminders_enabled", "date_joined"]
        read_only_fields = ["id", "role", "date_joined"]

    def validate_email(self, value):
        value = value.strip().lower()
        if User.objects.filter(email__iexact=value).exclude(pk=self.instance.pk).exists():
            raise serializers.ValidationError("Another account already uses this email.")
        return value

    def update(self, instance, validated_data):
        if "email" in validated_data and instance.username == instance.email:
            instance.username = validated_data["email"]
        return super().update(instance, validated_data)


class LogoutSerializer(serializers.Serializer):
    refresh = serializers.CharField()


class AdminUserSerializer(serializers.ModelSerializer):
    """Admin-only management view; this is the only place ``role`` is writable."""

    class Meta:
        model = User
        fields = ["id", "email", "first_name", "last_name", "role", "is_active", "timezone",
                  "reminders_enabled", "date_joined", "last_login"]
        read_only_fields = ["id", "email", "first_name", "last_name", "timezone", "reminders_enabled",
                            "date_joined", "last_login"]

    def validate(self, attrs):
        request = self.context.get("request")
        if request and self.instance and self.instance.pk == request.user.pk:
            if attrs.get("role", self.instance.role) != "admin" or attrs.get("is_active", True) is False:
                raise serializers.ValidationError(
                    "You cannot remove your own admin role or deactivate yourself. Ask another admin."
                )
        return attrs
