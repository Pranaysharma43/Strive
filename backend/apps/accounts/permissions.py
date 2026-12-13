from rest_framework.permissions import BasePermission


class IsMobileVerified(BasePermission):
    """Use on registry endpoints (later epics): requires a verified mobile."""

    message = "Please verify your mobile number first."

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_mobile_verified)
