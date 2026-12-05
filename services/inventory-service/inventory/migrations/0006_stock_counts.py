import django.db.models.deletion
from django.db import migrations, models
from django.db.models import Q


class Migration(migrations.Migration):
    dependencies = [("inventory", "0005_stock_transfers")]

    operations = [
        migrations.CreateModel(
            name="StockCount",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("company_id", models.BigIntegerField(db_index=True)),
                ("idempotency_key", models.CharField(max_length=100)),
                ("request_hash", models.CharField(max_length=64)),
                ("status", models.CharField(choices=[("COMPLETED", "Completed")], default="COMPLETED", max_length=20)),
                ("reference", models.CharField(blank=True, max_length=100)),
                ("notes", models.TextField(blank=True)),
                ("created_by", models.BigIntegerField(blank=True, null=True)),
                ("completed_at", models.DateTimeField(auto_now_add=True)),
                ("warehouse", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="stock_counts", to="inventory.warehouse")),
            ],
            options={
                "db_table": "stock_counts",
                "ordering": ["-completed_at"],
                "indexes": [models.Index(fields=["company_id", "-completed_at"], name="stock_count_company_date_idx")],
                "constraints": [models.UniqueConstraint(fields=("company_id", "idempotency_key"), name="unique_stock_count_key")],
            },
        ),
        migrations.CreateModel(
            name="StockCountItem",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("product_id", models.BigIntegerField(db_index=True)),
                ("system_quantity", models.DecimalField(decimal_places=3, max_digits=14)),
                ("counted_quantity", models.DecimalField(decimal_places=3, max_digits=14)),
                ("variance", models.DecimalField(decimal_places=3, max_digits=14)),
                ("stock_count", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="items", to="inventory.stockcount")),
            ],
            options={
                "db_table": "stock_count_items",
                "constraints": [
                    models.UniqueConstraint(fields=("stock_count", "product_id"), name="unique_stock_count_product"),
                    models.CheckConstraint(condition=Q(("system_quantity__gte", 0)), name="count_system_qty_nonnegative"),
                    models.CheckConstraint(condition=Q(("counted_quantity__gte", 0)), name="count_counted_qty_nonnegative"),
                ],
            },
        ),
    ]
