from rest_framework.permissions import BasePermission
from .models import UserRole, RolePermission


class HasRolePermission(BasePermission):

    def has_permission(self, request, view):

        if not request.user or not request.user.is_authenticated:
            return False

        required_permission = getattr(
            view,
            'required_permission',
            None
        )

        if not required_permission:
            return False

        return RolePermission.objects.filter(
            role__userrole__user=request.user,
            permission__code=required_permission
        ).exists()