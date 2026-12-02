from django.db import models
from django.db.models import Q


class PurchaseOrder(models.Model):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        SUBMITTED = "SUBMITTED", "Submitted"
        APPROVED = "APPROVED", "Approved"
        PARTIALLY_RECEIVED = "PARTIALLY_RECEIVED", "Partially Received"
        RECEIVED = "RECEIVED", "Received"
        CANCELLED = "CANCELLED", "Cancelled"

    company_id = models.BigIntegerField(db_index=True)
    supplier_id = models.BigIntegerField()
    order_number = models.CharField(max_length=50)
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.DRAFT)
    order_date = models.DateField()
    expected_delivery_date = models.DateField(null=True, blank=True)
    currency = models.CharField(max_length=3, default="MAD")
    subtotal = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    discount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    notes = models.TextField(blank=True)
    created_by = models.BigIntegerField(null=True, blank=True)
    approved_by = models.BigIntegerField(null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "purchase_orders"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["company_id", "order_number"], name="unique_purchase_order_number_per_company"),
            models.CheckConstraint(condition=Q(subtotal__gte=0), name="purchase_order_subtotal_nonnegative"),
            models.CheckConstraint(condition=Q(discount__gte=0), name="purchase_order_discount_nonnegative"),
            models.CheckConstraint(condition=Q(total__gte=0), name="purchase_order_total_nonnegative"),
        ]
        indexes = [
            models.Index(fields=["company_id", "status"], name="purchase_company_status_idx"),
            models.Index(fields=["company_id", "order_date"], name="purchase_company_date_idx"),
            models.Index(fields=["company_id", "supplier_id"], name="purchase_company_supplier_idx"),
        ]

    def __str__(self):
        return self.order_number


class PurchaseOrderItem(models.Model):
    order = models.ForeignKey(PurchaseOrder, on_delete=models.CASCADE, related_name="items")
    product_id = models.BigIntegerField()
    product_name = models.CharField(max_length=200)
    sku = models.CharField(max_length=100, blank=True)
    quantity = models.DecimalField(max_digits=14, decimal_places=3)
    received_quantity = models.DecimalField(max_digits=14, decimal_places=3, default=0)
    unit_cost = models.DecimalField(max_digits=14, decimal_places=2)
    subtotal = models.DecimalField(max_digits=14, decimal_places=2)

    class Meta:
        db_table = "purchase_order_items"
        constraints = [
            models.CheckConstraint(condition=Q(quantity__gt=0), name="purchase_item_quantity_positive"),
            models.CheckConstraint(condition=Q(received_quantity__gte=0), name="purchase_item_received_nonnegative"),
            models.CheckConstraint(condition=Q(received_quantity__lte=models.F("quantity")), name="purchase_item_received_lte_ordered"),
            models.CheckConstraint(condition=Q(unit_cost__gte=0), name="purchase_item_cost_nonnegative"),
            models.CheckConstraint(condition=Q(subtotal__gte=0), name="purchase_item_subtotal_nonnegative"),
        ]
        indexes = [models.Index(fields=["product_id"], name="purchase_item_product_idx")]

    def __str__(self):
        return f"{self.order.order_number} - {self.product_name}"
