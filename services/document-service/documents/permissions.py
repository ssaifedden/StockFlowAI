from rest_framework.permissions import BasePermission


class HasDocumentPermission(BasePermission):
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        required = getattr(view, "required_permission", None)
        return bool(required and required in getattr(request.user, "permissions", ()))
