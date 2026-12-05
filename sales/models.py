from django.db import models
from django.db.models import Q


class SalesOrder(models.Model):

    class Status(models.TextChoices):
        DRAFT = 'DRAFT', 'Draft'
        CONFIRMATION_PENDING = 'CONFIRMATION_PENDING', 'Confirmation Pending'
        CONFIRMED = 'CONFIRMED', 'Confirmed'
        CANCELLATION_PENDING = 'CANCELLATION_PENDING', 'Cancellation Pending'
        CANCELLED = 'CANCELLED', 'Cancelled'

    company_id = models.BigIntegerField(db_index=True)
    customer_id = models.BigIntegerField()

    order_number = models.CharField(max_length=50)

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.DRAFT
    )

    subtotal = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=0
    )

    discount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=0
    )

    tax_total = models.DecimalField(max_digits=14, decimal_places=2, default=0)

    total = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=0
    )

    notes = models.TextField(blank=True)

    created_by = models.BigIntegerField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'sales_orders'

        constraints = [
            models.UniqueConstraint(
                fields=['company_id', 'order_number'],
                name='unique_order_number_per_company'
            ),
            models.CheckConstraint(
                condition=Q(subtotal__gte=0),
                name='sales_order_subtotal_nonnegative'
            ),
            models.CheckConstraint(
                condition=Q(discount__gte=0),
                name='sales_order_discount_nonnegative'
            ),
            models.CheckConstraint(
                condition=Q(total__gte=0),
                name='sales_order_total_nonnegative'
            ),
        ]

        indexes = [
            models.Index(fields=['company_id', 'status']),
            models.Index(fields=['company_id', 'created_at']),
        ]

    def __str__(self):
        return self.order_number


class SalesOrderItem(models.Model):

    order = models.ForeignKey(
        SalesOrder,
        on_delete=models.CASCADE,
        related_name='items'
    )

    product_id = models.BigIntegerField()

    quantity = models.DecimalField(
        max_digits=14,
        decimal_places=3
    )

    unit_price = models.DecimalField(
        max_digits=14,
        decimal_places=2
    )

    subtotal = models.DecimalField(
        max_digits=14,
        decimal_places=2
    )

    tax_rate = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    tax_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)

    class Meta:
        db_table = 'sales_order_items'

        constraints = [
            models.CheckConstraint(
                condition=Q(quantity__gt=0),
                name='sales_item_quantity_positive'
            ),
            models.CheckConstraint(
                condition=Q(unit_price__gte=0),
                name='sales_item_unit_price_nonnegative'
            ),
            models.CheckConstraint(
                condition=Q(subtotal__gte=0),
                name='sales_item_subtotal_nonnegative'
            ),
        ]

    def __str__(self):
        return f"Order {self.order.order_number} - Product {self.product_id}"


class InvoiceSequence(models.Model):
    """Per-company invoice counter; row locking prevents duplicate numbers."""
    company_id = models.BigIntegerField()
    last_number = models.PositiveBigIntegerField(default=0)

    class Meta:
        db_table = "sales_invoice_sequences"
        constraints = [
            models.UniqueConstraint(fields=["company_id"], name="unique_invoice_sequence_company"),
        ]


class SalesInvoice(models.Model):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        ISSUED = "ISSUED", "Issued"
        PARTIALLY_PAID = "PARTIALLY_PAID", "Partially paid"
        PAID = "PAID", "Paid"
        VOID = "VOID", "Void"

    company_id = models.BigIntegerField(db_index=True)
    order = models.ForeignKey(SalesOrder, on_delete=models.PROTECT, related_name="invoices")
    customer_id = models.BigIntegerField(db_index=True)
    invoice_number = models.CharField(max_length=50)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    currency = models.CharField(max_length=3, default="MAD")
    customer_name = models.CharField(max_length=255)
    customer_email = models.EmailField(blank=True)
    issue_date = models.DateField(null=True, blank=True)
    due_date = models.DateField(null=True, blank=True)
    subtotal = models.DecimalField(max_digits=14, decimal_places=2)
    discount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    tax_total = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=14, decimal_places=2)
    amount_paid = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    notes = models.TextField(blank=True)
    issued_at = models.DateTimeField(null=True, blank=True)
    created_by = models.BigIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "sales_invoices"
        constraints = [
            models.UniqueConstraint(fields=["company_id", "invoice_number"], name="unique_invoice_number_company"),
            models.CheckConstraint(condition=Q(subtotal__gte=0), name="invoice_subtotal_nonnegative"),
            models.CheckConstraint(condition=Q(discount__gte=0), name="invoice_discount_nonnegative"),
            models.CheckConstraint(condition=Q(tax_total__gte=0), name="invoice_tax_nonnegative"),
            models.CheckConstraint(condition=Q(total__gte=0), name="invoice_total_nonnegative"),
            models.CheckConstraint(condition=Q(amount_paid__gte=0), name="invoice_amount_paid_nonnegative"),
            models.CheckConstraint(condition=Q(amount_paid__lte=models.F("total")), name="invoice_paid_lte_total"),
        ]
        indexes = [
            models.Index(fields=["company_id", "status"], name="sales_inv_company_status_idx"),
            models.Index(fields=["company_id", "issue_date"], name="sales_inv_company_date_idx"),
            models.Index(fields=["company_id", "customer_id"], name="sales_inv_company_customer_idx"),
        ]


class SalesInvoiceItem(models.Model):
    invoice = models.ForeignKey(SalesInvoice, on_delete=models.CASCADE, related_name="items")
    product_id = models.BigIntegerField()
    product_name = models.CharField(max_length=255)
    sku = models.CharField(max_length=100, blank=True)
    quantity = models.DecimalField(max_digits=14, decimal_places=3)
    unit_price = models.DecimalField(max_digits=14, decimal_places=2)
    subtotal = models.DecimalField(max_digits=14, decimal_places=2)
    tax_rate = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    tax_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)

    class Meta:
        db_table = "sales_invoice_items"
        constraints = [
            models.CheckConstraint(condition=Q(quantity__gt=0), name="invoice_item_quantity_positive"),
            models.CheckConstraint(condition=Q(unit_price__gte=0), name="invoice_item_price_nonnegative"),
            models.CheckConstraint(condition=Q(subtotal__gte=0), name="invoice_item_subtotal_nonnegative"),
        ]


class InvoicePayment(models.Model):
    class Method(models.TextChoices):
        CASH = "CASH", "Cash"
        BANK_TRANSFER = "BANK_TRANSFER", "Bank transfer"
        CARD = "CARD", "Card"
        CHEQUE = "CHEQUE", "Cheque"
        OTHER = "OTHER", "Other"

    company_id = models.BigIntegerField(db_index=True)
    invoice = models.ForeignKey(SalesInvoice, on_delete=models.PROTECT, related_name="payments")
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    method = models.CharField(max_length=20, choices=Method.choices)
    reference = models.CharField(max_length=100, blank=True)
    idempotency_key = models.CharField(max_length=100)
    received_at = models.DateTimeField()
    recorded_by = models.BigIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "sales_invoice_payments"
        constraints = [
            models.UniqueConstraint(fields=["company_id", "idempotency_key"], name="unique_payment_idempotency_company"),
            models.CheckConstraint(condition=Q(amount__gt=0), name="invoice_payment_amount_positive"),
        ]
        indexes = [models.Index(fields=["company_id", "received_at"], name="sales_pay_company_received_idx")]
