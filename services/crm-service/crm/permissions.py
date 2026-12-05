from rest_framework.permissions import BasePermission
class HasCRMAccess(BasePermission):
    def has_permission(self, request, view):
        u=request.user
        required=getattr(view,"required_permission",None)
        return bool(u and u.is_authenticated and required and required in u.permissions)
