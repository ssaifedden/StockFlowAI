from rest_framework.permissions import BasePermission,IsAuthenticated
class HasRolePermission(BasePermission):
 def has_permission(self,request,view):
  required=getattr(view,"required_permission",None)
  return bool(request.user and request.user.is_authenticated and required and required in getattr(request.user,"permissions",()))
class RolePermissionRequiredMixin:
 permission_map={}
 def get_permissions(self):
  self.required_permission=self.permission_map.get("read" if self.request.method.upper() in ("GET","HEAD","OPTIONS") else "write")
  return [IsAuthenticated(),HasRolePermission()]
