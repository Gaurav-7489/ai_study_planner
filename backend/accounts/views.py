from django.contrib.auth import get_user_model
from rest_framework import generics, mixins, status, viewsets
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from .permissions import IsAdminRole
from .serializers import (AdminUserSerializer, LoginSerializer, LogoutSerializer, ProfileSerializer,
                          RegisterSerializer, UserSerializer)

User = get_user_model()


def _jti(raw):
    try:
        return RefreshToken(raw, verify=False).get("jti")
    except TokenError:
        return None


class RegisterView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        refresh = RefreshToken.for_user(user)
        return Response(
            {"refresh": str(refresh), "access": str(refresh.access_token), "user": UserSerializer(user).data},
            status=status.HTTP_201_CREATED,
        )


class LoginView(TokenObtainPairView):
    permission_classes = [AllowAny]
    authentication_classes = []
    serializer_class = LoginSerializer


class LogoutView(APIView):
    """Blacklists the supplied refresh token so it can never be used again."""

    def post(self, request):
        serializer = LogoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        raw = serializer.validated_data["refresh"]
        try:
            token = RefreshToken(raw)
        except TokenError:
            # An already-revoked token is a successful logout (idempotent); anything else is a client error.
            if BlacklistedToken.objects.filter(token__jti=_jti(raw), token__user=request.user).exists():
                return Response(status=status.HTTP_204_NO_CONTENT)
            return Response({"detail": "The refresh token is invalid or already expired."},
                            status=status.HTTP_400_BAD_REQUEST)
        if str(token.get("user_id")) != str(request.user.pk):
            return Response({"detail": "This refresh token does not belong to you."},
                            status=status.HTTP_403_FORBIDDEN)
        try:
            token.blacklist()
        except TokenError:
            pass  # already blacklisted: logout is idempotent
        return Response(status=status.HTTP_204_NO_CONTENT)


class ProfileView(generics.RetrieveUpdateAPIView):
    serializer_class = ProfileSerializer
    http_method_names = ["get", "patch", "head", "options"]

    def get_object(self):
        return self.request.user


class AdminUserViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.UpdateModelMixin,
                       viewsets.GenericViewSet):
    """Admin-only user management: list, inspect and change role / active flag."""

    permission_classes = [IsAdminRole]
    serializer_class = AdminUserSerializer
    http_method_names = ["get", "patch", "head", "options"]

    def get_queryset(self):
        qs = User.objects.order_by("id")
        role = self.request.query_params.get("role")
        search = self.request.query_params.get("search")
        if role:
            qs = qs.filter(role=role)
        if search:
            qs = qs.filter(email__icontains=search)
        return qs
