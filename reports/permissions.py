from rest_framework.permissions import BasePermission
from accounts.models import RolePermission


class HasAllReportPermissions(BasePermission):
    """Allow users with the explicit report-level permission to view aggregated reports.

    Dashboard data spans sales, inventory, and purchasing databases. The RBAC
    catalogue exposes VIEW_REPORTS as the single capability for this combined
    reporting surface; requiring domain codes that do not exist in the
    catalogue makes the dashboard inaccessible even to authorized admins.
    Individual domain APIs continue enforcing their own permissions.
    """

    required_codes = ("VIEW_REPORTS",)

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
