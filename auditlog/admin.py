from django.contrib import admin

from .models import AuditEvent


@admin.register(AuditEvent)
class AuditEventAdmin(admin.ModelAdmin):
    list_display = ("id", "company_id", "actor_id", "action", "status_code", "created_at")
    list_filter = ("action", "method", "status_code", "created_at")
    search_fields = ("company_id", "actor_id", "path", "request_id")
    readonly_fields = (
        "company_id", "actor_id", "action", "resource", "method", "path",
        "status_code", "request_id", "ip_address", "user_agent", "metadata",
        "created_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
