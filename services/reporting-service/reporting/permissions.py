from rest_framework.permissions import BasePermission
class ReportPermission(BasePermission):
    def has_permission(self,request,view):
        required=getattr(view,"required_permission","VIEW_REPORTS")
        return bool(request.user and request.user.is_authenticated and required in request.user.permissions)
