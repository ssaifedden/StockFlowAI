from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [("purchases", "0002_goods_receipts")]

    operations = [
        migrations.CreateModel(
            name="SupplierReturn",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("company_id", models.BigIntegerField(db_index=True)),
                ("warehouse_id", models.BigIntegerField()),
                ("return_number", models.CharField(max_length=50)),
                ("reason", models.CharField(max_length=500)),
                ("idempotency_key", models.CharField(max_length=100)),
                ("request_hash", models.CharField(max_length=64)),
                ("status", models.CharField(choices=[("COMPLETED", "Completed")], default="COMPLETED", max_length=16)),
                ("created_by", models.BigIntegerField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("order", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="supplier_returns", to="purchases.purchaseorder")),
            ],
            options={
                "db_table": "supplier_returns",
                "ordering": ["-created_at"],
                "indexes": [models.Index(fields=["company_id", "order"], name="supplier_return_order_idx")],
                "constraints": [
                    models.UniqueConstraint(fields=("company_id", "return_number"), name="unique_supplier_return_number"),
                    models.UniqueConstraint(fields=("company_id", "idempotency_key"), name="unique_supplier_return_key"),
                ],
            },
        ),
        migrations.CreateModel(
            name="SupplierReturnItem",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("goods_receipt_item_id", models.BigIntegerField()),
                ("product_id", models.BigIntegerField()),
                ("product_name", models.CharField(max_length=200)),
                ("quantity", models.DecimalField(decimal_places=3, max_digits=14)),
                ("supplier_return", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="items", to="purchases.supplierreturn")),
            ],
            options={
                "db_table": "supplier_return_items",
                "indexes": [models.Index(fields=["product_id"], name="supplier_return_product_idx")],
                "constraints": [
                    models.CheckConstraint(condition=models.Q(("quantity__gt", 0)), name="supplier_return_quantity_positive"),
                    models.UniqueConstraint(fields=("supplier_return", "goods_receipt_item_id"), name="unique_return_receipt_line"),
                ],
            },
        ),
    ]
