"""Permission checks shared by the services that authenticate through Auth Service.

A view names the permission code it needs, and the check looks it up in the
``Principal.permissions`` that Auth returned:

    class ProductList(APIView):
        permission_classes = [HasRequiredPermission]
        required_permission = "VIEW_PRODUCTS"

Views that need one code to read and another to write use ``RolePermissionRequiredMixin``
with ``permission_map = {"read": "VIEW_STOCK", "write": "MANAGE_STOCK"}``.
A view that names no permission is refused (deny by default).
"""
from rest_framework.permissions import SAFE_METHODS, BasePermission, IsAuthenticated


class HasRequiredPermission(BasePermission):
    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        required = getattr(view, "required_permission", None)
        return bool(required and required in getattr(user, "permissions", ()))


class RolePermissionRequiredMixin:
    permission_map = {}

    def get_permissions(self):
        action = "read" if self.request.method.upper() in SAFE_METHODS else "write"
        self.required_permission = self.permission_map.get(action)
        return [IsAuthenticated(), HasRequiredPermission()]
