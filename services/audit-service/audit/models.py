from django.db import models


class AuditEvent(models.Model):
    """Append-only record of an authenticated API mutation in any service."""

    event_id = models.UUIDField(unique=True, editable=False)
    source_service = models.CharField(max_length=60, db_index=True)
    company_id = models.BigIntegerField(db_index=True)
    actor_id = models.BigIntegerField(null=True, blank=True, db_index=True)
    actor_email = models.CharField(max_length=254, blank=True)
    action = models.CharField(max_length=120, db_index=True)
    resource = models.CharField(max_length=160, blank=True)
    method = models.CharField(max_length=10)
    path = models.CharField(max_length=500)
    status_code = models.PositiveSmallIntegerField()
    request_id = models.CharField(max_length=100, blank=True, db_index=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=500, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    occurred_at = models.DateTimeField(db_index=True)
    received_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "audit_events"
        ordering = ["-occurred_at", "-id"]
        indexes = [
            models.Index(fields=["company_id", "-occurred_at"], name="audit_company_date_idx"),
            models.Index(fields=["company_id", "action"], name="audit_company_action_idx"),
            models.Index(fields=["company_id", "source_service"], name="audit_company_service_idx"),
        ]

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise RuntimeError("Audit events are append-only and cannot be modified.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise RuntimeError("Audit events are append-only and cannot be deleted.")

    def __str__(self):
        return f"{self.action} by {self.actor_id} at {self.occurred_at}"
