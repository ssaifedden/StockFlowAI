from rest_framework.permissions import BasePermission

class HasCatalogPermission(BasePermission):
    def has_permission(self, request, view):
        principal = request.user
        required = getattr(view, "required_permission", None)
        return bool(principal and principal.is_authenticated and required and required in principal.permissions)
