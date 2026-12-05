from rest_framework.permissions import BasePermission, IsAuthenticated

from .models import RolePermission


class HasRolePermission(BasePermission):
    """Check whether the authenticated user's role grants the required code."""

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False

        required_permission = getattr(view, "required_permission", None)
        if not required_permission:
            return False

        # Tokens issued by the extracted Auth Service carry the authoritative
        # permission catalogue. Legacy tokens continue to use the local RBAC tables.
        auth_permissions = getattr(getattr(request, "auth", None), "permissions", None)
        if auth_permissions is not None:
            return required_permission in auth_permissions

        return RolePermission.objects.filter(
            role__userrole__user=request.user,
            permission__code=required_permission,
        ).exists()


class RolePermissionRequiredMixin:
    """
    Resolve a permission code by HTTP method before DRF checks permissions.

    Views define permission_map, for example:
    {"read": "VIEW_STOCK", "write": "MANAGE_STOCK"}.
    """

    permission_map = {}

    def get_permissions(self):
        method = self.request.method.upper()
        if method in ("GET", "HEAD", "OPTIONS"):
            self.required_permission = self.permission_map.get("read")
        else:
            self.required_permission = self.permission_map.get("write")

        return [IsAuthenticated(), HasRolePermission()]
