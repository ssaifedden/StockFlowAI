from django.db import models


class AuditEvent(models.Model):
    """Append-only record of an authenticated API mutation."""

    company_id = models.BigIntegerField(db_index=True)
    actor_id = models.BigIntegerField(null=True, blank=True, db_index=True)
    action = models.CharField(max_length=120, db_index=True)
    resource = models.CharField(max_length=160, blank=True)
    method = models.CharField(max_length=10)
    path = models.CharField(max_length=500)
    status_code = models.PositiveSmallIntegerField()
    request_id = models.CharField(max_length=100, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=500, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "audit_events"
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["company_id", "-created_at"], name="audit_company_date_idx"),
            models.Index(fields=["company_id", "action"], name="audit_company_action_idx"),
        ]

    def __str__(self):
        return f"{self.action} by {self.actor_id} at {self.created_at}"
