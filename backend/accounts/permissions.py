from rest_framework.permissions import BasePermission


class IsAdminRole(BasePermission):
    """Only authenticated users whose application role is ``admin``."""

    message = "Administrator access is required for this action."

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.is_active and user.role == "admin")
