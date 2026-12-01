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