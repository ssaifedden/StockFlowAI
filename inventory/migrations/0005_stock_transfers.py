import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("inventory", "0004_stockoperation_stockmovement_operation"),
    ]

    operations = [
        migrations.CreateModel(
            name="StockTransfer",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("company_id", models.BigIntegerField(db_index=True)),
                ("idempotency_key", models.CharField(max_length=100)),
                ("request_hash", models.CharField(max_length=64)),
                ("status", models.CharField(choices=[("COMPLETED", "Completed")], default="COMPLETED", max_length=20)),
                ("reference", models.CharField(blank=True, max_length=100)),
                ("notes", models.TextField(blank=True)),
                ("created_by", models.BigIntegerField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("destination_warehouse", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="incoming_transfers", to="inventory.warehouse")),
                ("source_warehouse", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="outgoing_transfers", to="inventory.warehouse")),
            ],
            options={
                "db_table": "stock_transfers",
                "ordering": ["-created_at"],
                "indexes": [models.Index(fields=["company_id", "-created_at"], name="transfer_company_date_idx")],
                "constraints": [
                    models.UniqueConstraint(fields=("company_id", "idempotency_key"), name="unique_stock_transfer_key"),
                    models.CheckConstraint(condition=~models.Q(("source_warehouse", models.F("destination_warehouse"))), name="stock_transfer_different_warehouses"),
                ],
            },
        ),
        migrations.CreateModel(
            name="StockTransferItem",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("product_id", models.BigIntegerField(db_index=True)),
                ("quantity", models.DecimalField(decimal_places=3, max_digits=14)),
                ("transfer", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="items", to="inventory.stocktransfer")),
            ],
            options={
                "db_table": "stock_transfer_items",
                "constraints": [
                    models.UniqueConstraint(fields=("transfer", "product_id"), name="unique_transfer_product"),
                    models.CheckConstraint(condition=models.Q(("quantity__gt", 0)), name="transfer_item_quantity_positive"),
                ],
            },
        ),
    ]
