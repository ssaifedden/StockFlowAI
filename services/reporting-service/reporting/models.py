from django.db import models
class EventFact(models.Model):
    event_id = models.UUIDField(unique=True)
    event_type = models.CharField(max_length=160, db_index=True)
    company_id = models.BigIntegerField(db_index=True)
    occurred_at = models.DateTimeField(db_index=True)
    payload = models.JSONField(default=dict)
    class Meta:
        db_table = "reporting_event_facts"
        indexes = [models.Index(fields=["company_id", "event_type", "occurred_at"], name="report_fact_company_type_idx")]
