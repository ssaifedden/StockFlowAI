
from django.db import models
from django.db.models import Q


class Customer(models.Model):
    company_id = models.BigIntegerField(db_index=True)

    name = models.CharField(max_length=150)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=30, blank=True)
    address = models.TextField(blank=True)
    ice = models.CharField(max_length=15, blank=True)

    credit_limit = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=0
    )

    is_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'customers'
        ordering = ['name']
        constraints = [
            models.CheckConstraint(
                condition=Q(credit_limit__gte=0),
                name='customer_credit_limit_non_negative'
            )
        ]
        indexes = [
            models.Index(
                fields=['company_id', 'name'],
                name='customer_company_name_idx'
            )
        ]

    def __str__(self):
        return self.name


class Supplier(models.Model):
    company_id = models.BigIntegerField(db_index=True)

    name = models.CharField(max_length=150)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=30, blank=True)
    address = models.TextField(blank=True)
    ice = models.CharField(max_length=15, blank=True)

    lead_time_days = models.PositiveIntegerField(default=0)

    is_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'suppliers'
        ordering = ['name']
        indexes = [
            models.Index(
                fields=['company_id', 'name'],
                name='supplier_company_name_idx'
            )
        ]

    def __str__(self):
        return self.name
