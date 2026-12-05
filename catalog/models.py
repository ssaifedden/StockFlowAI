from django.db import models


class Category(models.Model):
    company_id = models.BigIntegerField(db_index=True)

    name = models.CharField(max_length=150)
    description = models.TextField(blank=True)

    is_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'categories'
        ordering = ['name']
        constraints = [
            models.UniqueConstraint(
                fields=['company_id', 'name'],
                name='unique_category_per_company'
            )
        ]

    def __str__(self):
        return self.name


class Product(models.Model):
    company_id = models.BigIntegerField(db_index=True)

    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name='products'
    )

    name = models.CharField(max_length=200)
    sku = models.CharField(max_length=100)
    barcode = models.CharField(max_length=100, blank=True, null=True)

    description = models.TextField(blank=True)

    purchase_price = models.DecimalField(
        max_digits=12,
        decimal_places=2
    )

    selling_price = models.DecimalField(
        max_digits=12,
        decimal_places=2
    )

    # Configurable percentage; the default is the common standard rate,
    # while companies can select 0 or another legally applicable rate.
    tax_rate = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=20.00,
    )

    unit = models.CharField(max_length=30, default='unit')

    is_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'products'
        ordering = ['name']
        constraints = [
            models.UniqueConstraint(
                fields=['company_id', 'sku'],
                name='unique_sku_per_company'
            )
        ]

    def __str__(self):
        return self.name