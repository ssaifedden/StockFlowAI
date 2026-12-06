"""Local projections of business events. The AI Service owns no business data:
these tables are rebuilt from events (live consumer or backfill from Reporting)."""
from django.db import models


class DemandEvent(models.Model):
    """Units leaving stock for a sales order (positive) or coming back on cancellation (negative)."""

    company_id = models.BigIntegerField()
    product_id = models.BigIntegerField()
    warehouse_id = models.BigIntegerField(null=True)
    quantity = models.DecimalField(max_digits=14, decimal_places=3)
    occurred_at = models.DateTimeField()
    source_key = models.CharField(max_length=120, blank=True)

    class Meta:
        db_table = "ai_demand_events"
        indexes = [models.Index(fields=["company_id", "product_id", "occurred_at"], name="ai_demand_company_idx")]


class PurchaseLine(models.Model):
    """Approved purchase quantities per order and product: on-order stock and last known supplier/cost."""

    class Status(models.TextChoices):
        OPEN = "OPEN"
        CLOSED = "CLOSED"
        CANCELLED = "CANCELLED"

    company_id = models.BigIntegerField()
    order_id = models.BigIntegerField()
    supplier_id = models.BigIntegerField()
    product_id = models.BigIntegerField()
    quantity = models.DecimalField(max_digits=14, decimal_places=3)
    received_quantity = models.DecimalField(max_digits=14, decimal_places=3, default=0)
    unit_cost = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    approved_at = models.DateTimeField()
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.OPEN)

    class Meta:
        db_table = "ai_purchase_lines"
        constraints = [
            models.UniqueConstraint(fields=["company_id", "order_id", "product_id"], name="ai_purchase_line_unique")
        ]
        indexes = [models.Index(fields=["company_id", "product_id", "status"], name="ai_purchase_line_product_idx")]


class ReceiptSample(models.Model):
    """One goods receipt against an approved order: approval → receipt is a measured supplier lead time."""

    company_id = models.BigIntegerField()
    supplier_id = models.BigIntegerField()
    order_id = models.BigIntegerField()
    receipt_id = models.BigIntegerField()
    approved_at = models.DateTimeField()
    received_at = models.DateTimeField()

    class Meta:
        db_table = "ai_receipt_samples"
        constraints = [models.UniqueConstraint(fields=["company_id", "receipt_id"], name="ai_receipt_unique")]
        indexes = [models.Index(fields=["company_id", "supplier_id"], name="ai_receipt_supplier_idx")]

    @property
    def lead_days(self) -> float:
        return max(0.0, (self.received_at - self.approved_at).total_seconds() / 86400)
