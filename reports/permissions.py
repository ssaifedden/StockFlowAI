from rest_framework.permissions import BasePermission, IsAuthenticated
from accounts.models import RolePermission


class HasAllReportPermissions(BasePermission):
    required_codes = ("VIEW_INVOICES", "VIEW_STOCK", "VIEW_PURCHASES")

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        granted = set(
            RolePermission.objects.filter(
                role__userrole__user=request.user,
                permission__code__in=self.required_codes,
            ).values_list("permission__code", flat=True)
        )
        return set(self.required_codes).issubset(granted)
