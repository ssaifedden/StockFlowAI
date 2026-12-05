from django.db import models
from django.db.models import Q


class Warehouse(models.Model):

    company_id = models.BigIntegerField(db_index=True)

    name = models.CharField(max_length=150)

    address = models.TextField(blank=True)

    is_default = models.BooleanField(default=False)

    is_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'warehouses'

        ordering = ['name']

        constraints = [
            models.UniqueConstraint(
                fields=['company_id'],
                condition=Q(is_default=True, is_active=True),
                name='unique_active_default_warehouse_per_company'
            )
        ]

    def __str__(self):
        return self.name


class StockBalance(models.Model):

    company_id = models.BigIntegerField(db_index=True)

    warehouse = models.ForeignKey(
        Warehouse,
        on_delete=models.PROTECT,
        related_name='stock_balances'
    )

    product_id = models.BigIntegerField(db_index=True)

    quantity = models.DecimalField(
        max_digits=14,
        decimal_places=3,
        default=0
    )

    minimum_stock = models.DecimalField(
        max_digits=14,
        decimal_places=3,
        default=0
    )

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'stock_balances'

        ordering = ['product_id']

        constraints = [
            models.UniqueConstraint(
                fields=['company_id', 'warehouse', 'product_id'],
                name='unique_product_stock_per_warehouse'
            ),

            models.CheckConstraint(
                condition=Q(quantity__gte=0),
                name='stock_quantity_non_negative'
            ),

            models.CheckConstraint(
                condition=Q(minimum_stock__gte=0),
                name='minimum_stock_non_negative'
            ),
        ]

    def __str__(self):
        return f"Product {self.product_id} - Stock: {self.quantity}"


class StockOperation(models.Model):

    class OperationType(models.TextChoices):
        STOCK_OUT = 'STOCK_OUT', 'Stock Out'
        STOCK_IN = 'STOCK_IN', 'Stock In'

    company_id = models.BigIntegerField(db_index=True)

    idempotency_key = models.CharField(max_length=100)

    operation_type = models.CharField(
        max_length=20,
        choices=OperationType.choices
    )

    request_hash = models.CharField(max_length=64)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'stock_operations'

        constraints = [
            models.UniqueConstraint(
                fields=['company_id', 'idempotency_key'],
                name='unique_stock_operation_key'
            )
        ]

    def __str__(self):
        return f"{self.operation_type} - {self.idempotency_key}"


class StockMovement(models.Model):

    class MovementType(models.TextChoices):
        IN = 'IN', 'Stock In'
        OUT = 'OUT', 'Stock Out'
        ADJUSTMENT = 'ADJUSTMENT', 'Stock Adjustment'

    company_id = models.BigIntegerField(db_index=True)

    operation = models.ForeignKey(
        StockOperation,
        on_delete=models.PROTECT,
        related_name='movements',
        null=True,
        blank=True
    )

    warehouse = models.ForeignKey(
        Warehouse,
        on_delete=models.PROTECT,
        related_name='stock_movements'
    )

    product_id = models.BigIntegerField(db_index=True)

    movement_type = models.CharField(
        max_length=20,
        choices=MovementType.choices
    )

    quantity = models.DecimalField(
        max_digits=14,
        decimal_places=3
    )

    quantity_before = models.DecimalField(
        max_digits=14,
        decimal_places=3
    )

    quantity_after = models.DecimalField(
        max_digits=14,
        decimal_places=3
    )

    reference = models.CharField(
        max_length=100,
        blank=True
    )

    notes = models.TextField(blank=True)

    created_by = models.BigIntegerField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'stock_movements'

        ordering = ['-created_at']

        constraints = [
            models.CheckConstraint(
                condition=Q(quantity__gt=0),
                name='movement_quantity_positive'
            ),

            models.CheckConstraint(
                condition=Q(quantity_before__gte=0),
                name='movement_quantity_before_non_negative'
            ),

            models.CheckConstraint(
                condition=Q(quantity_after__gte=0),
                name='movement_quantity_after_non_negative'
            ),
        ]

        indexes = [
            models.Index(
                fields=['company_id', 'product_id'],
                name='movement_company_product_idx'
            ),

            models.Index(
                fields=['warehouse', '-created_at'],
                name='movement_warehouse_date_idx'
            ),
        ]

    def __str__(self):
        return (
            f"{self.movement_type} - "
            f"Product {self.product_id} - "
            f"Quantity {self.quantity}"
        )

class StockTransfer(models.Model):
    class Status(models.TextChoices):
        COMPLETED = "COMPLETED", "Completed"

    company_id = models.BigIntegerField(db_index=True)
    source_warehouse = models.ForeignKey(
        Warehouse, on_delete=models.PROTECT, related_name="outgoing_transfers"
    )
    destination_warehouse = models.ForeignKey(
        Warehouse, on_delete=models.PROTECT, related_name="incoming_transfers"
    )
    idempotency_key = models.CharField(max_length=100)
    request_hash = models.CharField(max_length=64)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.COMPLETED)
    reference = models.CharField(max_length=100, blank=True)
    notes = models.TextField(blank=True)
    created_by = models.BigIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "stock_transfers"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["company_id", "idempotency_key"],
                name="unique_stock_transfer_key",
            ),
            models.CheckConstraint(
                condition=~Q(source_warehouse=models.F("destination_warehouse")),
                name="stock_transfer_different_warehouses",
            ),
        ]
        indexes = [
            models.Index(fields=["company_id", "-created_at"], name="transfer_company_date_idx")
        ]


class StockTransferItem(models.Model):
    transfer = models.ForeignKey(
        StockTransfer, on_delete=models.PROTECT, related_name="items"
    )
    product_id = models.BigIntegerField(db_index=True)
    quantity = models.DecimalField(max_digits=14, decimal_places=3)

    class Meta:
        db_table = "stock_transfer_items"
        constraints = [
            models.UniqueConstraint(
                fields=["transfer", "product_id"],
                name="unique_transfer_product",
            ),
            models.CheckConstraint(
                condition=Q(quantity__gt=0),
                name="transfer_item_quantity_positive",
            ),
        ]


class StockCount(models.Model):
    class Status(models.TextChoices):
        COMPLETED = "COMPLETED", "Completed"

    company_id = models.BigIntegerField(db_index=True)
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, related_name="stock_counts")
    idempotency_key = models.CharField(max_length=100)
    request_hash = models.CharField(max_length=64)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.COMPLETED)
    reference = models.CharField(max_length=100, blank=True)
    notes = models.TextField(blank=True)
    created_by = models.BigIntegerField(null=True, blank=True)
    completed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "stock_counts"
        ordering = ["-completed_at"]
        constraints = [
            models.UniqueConstraint(fields=["company_id", "idempotency_key"], name="unique_stock_count_key"),
        ]
        indexes = [
            models.Index(fields=["company_id", "-completed_at"], name="stock_count_company_date_idx"),
        ]


class StockCountItem(models.Model):
    stock_count = models.ForeignKey(StockCount, on_delete=models.PROTECT, related_name="items")
    product_id = models.BigIntegerField(db_index=True)
    system_quantity = models.DecimalField(max_digits=14, decimal_places=3)
    counted_quantity = models.DecimalField(max_digits=14, decimal_places=3)
    variance = models.DecimalField(max_digits=14, decimal_places=3)

    class Meta:
        db_table = "stock_count_items"
        constraints = [
            models.UniqueConstraint(fields=["stock_count", "product_id"], name="unique_stock_count_product"),
            models.CheckConstraint(condition=Q(system_quantity__gte=0), name="count_system_qty_nonnegative"),
            models.CheckConstraint(condition=Q(counted_quantity__gte=0), name="count_counted_qty_nonnegative"),
        ]
