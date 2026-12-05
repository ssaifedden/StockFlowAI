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
    tax_total = models.DecimalField(max_digits=14, decimal_places=2, default=0)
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
    tax_rate = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    tax_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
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


class GoodsReceipt(models.Model):
    """A posted supplier delivery, linked to one approved purchase order."""

    class Status(models.TextChoices):
        PENDING_APPROVAL = "PENDING_APPROVAL", "Pending approval"
        PENDING_INVENTORY = "PENDING_INVENTORY", "Pending inventory"
        COMPLETED = "COMPLETED", "Completed"

    company_id = models.BigIntegerField(db_index=True)
    order = models.ForeignKey(PurchaseOrder, on_delete=models.PROTECT, related_name="receipts")
    warehouse_id = models.BigIntegerField()
    idempotency_key = models.CharField(max_length=100)
    request_hash = models.CharField(max_length=64)
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.COMPLETED)
    received_by = models.BigIntegerField(null=True, blank=True)
    received_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "goods_receipts"
        ordering = ["-received_at"]
        constraints = [
            models.UniqueConstraint(fields=["company_id", "idempotency_key"], name="unique_goods_receipt_key"),
        ]
        indexes = [
            models.Index(fields=["company_id", "order"], name="receipt_company_order_idx"),
        ]

    def __str__(self):
        return f"Receipt {self.pk} - {self.order.order_number}"


class GoodsReceiptItem(models.Model):
    receipt = models.ForeignKey(GoodsReceipt, on_delete=models.CASCADE, related_name="items")
    purchase_order_item_id = models.BigIntegerField()
    product_id = models.BigIntegerField()
    product_name = models.CharField(max_length=200)
    quantity = models.DecimalField(max_digits=14, decimal_places=3)

    class Meta:
        db_table = "goods_receipt_items"
        constraints = [
            models.CheckConstraint(condition=Q(quantity__gt=0), name="goods_receipt_item_quantity_positive"),
            models.UniqueConstraint(fields=["receipt", "purchase_order_item_id"], name="unique_receipt_order_line"),
        ]
        indexes = [models.Index(fields=["product_id"], name="receipt_item_product_idx")]

    def __str__(self):
        return f"{self.product_name} - {self.quantity}"


class SupplierReturn(models.Model):
    class Status(models.TextChoices):
        PENDING_APPROVAL = "PENDING_APPROVAL", "Pending approval"
        PENDING_INVENTORY = "PENDING_INVENTORY", "Pending inventory"
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"

    company_id = models.BigIntegerField(db_index=True)
    order = models.ForeignKey(PurchaseOrder, on_delete=models.PROTECT, related_name="supplier_returns")
    warehouse_id = models.BigIntegerField()
    return_number = models.CharField(max_length=50)
    reason = models.CharField(max_length=500)
    idempotency_key = models.CharField(max_length=100)
    request_hash = models.CharField(max_length=64)
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.PENDING_APPROVAL)
    created_by = models.BigIntegerField(null=True, blank=True)
    approved_by = models.BigIntegerField(null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "supplier_returns"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["company_id", "return_number"], name="unique_supplier_return_number"),
            models.UniqueConstraint(fields=["company_id", "idempotency_key"], name="unique_supplier_return_key"),
        ]
        indexes = [models.Index(fields=["company_id", "order"], name="supplier_return_order_idx")]

    def __str__(self):
        return self.return_number


class SupplierReturnItem(models.Model):
    supplier_return = models.ForeignKey(SupplierReturn, on_delete=models.CASCADE, related_name="items")
    goods_receipt_item_id = models.BigIntegerField()
    product_id = models.BigIntegerField()
    product_name = models.CharField(max_length=200)
    quantity = models.DecimalField(max_digits=14, decimal_places=3)

    class Meta:
        db_table = "supplier_return_items"
        constraints = [
            models.CheckConstraint(condition=Q(quantity__gt=0), name="supplier_return_quantity_positive"),
            models.UniqueConstraint(fields=["supplier_return", "goods_receipt_item_id"], name="unique_return_receipt_line"),
        ]
        indexes = [models.Index(fields=["product_id"], name="supplier_return_product_idx")]


class SupplierInvoiceDraft(models.Model):
    """Human-reviewed supplier invoice header imported from a source document.

    Drafts do not post payments, accounting entries, or inventory movements.
    """

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        REVIEWED = "REVIEWED", "Reviewed"
        CANCELLED = "CANCELLED", "Cancelled"

    company_id = models.BigIntegerField(db_index=True)
    supplier_id = models.BigIntegerField()
    source_document_id = models.UUIDField()
    purchase_order = models.ForeignKey(PurchaseOrder, null=True, blank=True, on_delete=models.PROTECT, related_name="supplier_invoice_drafts")
    invoice_number = models.CharField(max_length=100)
    invoice_date = models.DateField()
    currency = models.CharField(max_length=3, default="MAD")
    total = models.DecimalField(max_digits=14, decimal_places=2)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.DRAFT)
    notes = models.TextField(blank=True)
    created_by = models.BigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "supplier_invoice_drafts"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=("company_id", "supplier_id", "invoice_number"),
                name="unique_supplier_invoice_draft_number",
            ),
        ]
        indexes = [
            models.Index(fields=("company_id", "status"), name="supplier_inv_company_status"),
            models.Index(fields=("company_id", "supplier_id"), name="supplier_inv_company_supplier"),
        ]

    def __str__(self):
        return f"{self.invoice_number} - supplier {self.supplier_id}"



class SupplierInvoiceDraftLine(models.Model):
    """Human-entered/reviewed invoice line; no inventory or ledger side effects."""

    draft = models.ForeignKey(SupplierInvoiceDraft, on_delete=models.CASCADE, related_name="lines")
    line_number = models.PositiveIntegerField()
    description = models.CharField(max_length=500)
    product_id = models.BigIntegerField(null=True, blank=True)
    purchase_order_item_id = models.BigIntegerField(null=True, blank=True)
    quantity = models.DecimalField(max_digits=14, decimal_places=3)
    unit_price = models.DecimalField(max_digits=14, decimal_places=2)
    tax_rate = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    tax_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    line_total = models.DecimalField(max_digits=14, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "supplier_invoice_draft_lines"
        ordering = ["line_number"]
        constraints = [
            models.UniqueConstraint(fields=("draft", "line_number"), name="unique_supplier_invoice_line_number"),
            models.CheckConstraint(condition=Q(quantity__gt=0), name="supplier_invoice_line_quantity_positive"),
            models.CheckConstraint(condition=Q(unit_price__gte=0), name="supplier_invoice_line_price_nonnegative"),
            models.CheckConstraint(condition=Q(tax_rate__gte=0) & Q(tax_rate__lte=100), name="supplier_invoice_line_tax_rate_range"),
        ]

