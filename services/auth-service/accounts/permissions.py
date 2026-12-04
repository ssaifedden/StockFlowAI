from rest_framework.permissions import BasePermission

from .models import RolePermission, UserRole


class HasPermissionCode(BasePermission):
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        code = getattr(view, "required_permission", None)
        if not code:
            return False
        return RolePermission.objects.filter(
            role__user_assignments__user=request.user,
            permission__code=code,
        ).exists()


def user_role_names(user):
    return list(
        UserRole.objects.filter(user=user)
        .select_related("role")
        .values_list("role__name", flat=True)
    )
