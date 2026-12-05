# Goods receipt audit trail and purchase-order receipt quantities.
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [("purchases", "0001_initial")]

    operations = [
        migrations.CreateModel(
            name="GoodsReceipt",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("company_id", models.BigIntegerField(db_index=True)),
                ("warehouse_id", models.BigIntegerField()),
                ("idempotency_key", models.CharField(max_length=100)),
                ("request_hash", models.CharField(max_length=64)),
                ("status", models.CharField(choices=[("COMPLETED", "Completed")], default="COMPLETED", max_length=16)),
                ("received_by", models.BigIntegerField(blank=True, null=True)),
                ("received_at", models.DateTimeField(auto_now_add=True)),
                ("order", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="receipts", to="purchases.purchaseorder")),
            ],
            options={
                "db_table": "goods_receipts",
                "ordering": ["-received_at"],
                "indexes": [models.Index(fields=["company_id", "order"], name="receipt_company_order_idx")],
                "constraints": [models.UniqueConstraint(fields=("company_id", "idempotency_key"), name="unique_goods_receipt_key")],
            },
        ),
        migrations.CreateModel(
            name="GoodsReceiptItem",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("purchase_order_item_id", models.BigIntegerField()),
                ("product_id", models.BigIntegerField()),
                ("product_name", models.CharField(max_length=200)),
                ("quantity", models.DecimalField(decimal_places=3, max_digits=14)),
                ("receipt", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="items", to="purchases.goodsreceipt")),
            ],
            options={
                "db_table": "goods_receipt_items",
                "indexes": [models.Index(fields=["product_id"], name="receipt_item_product_idx")],
                "constraints": [
                    models.CheckConstraint(condition=models.Q(("quantity__gt", 0)), name="goods_receipt_item_quantity_positive"),
                    models.UniqueConstraint(fields=("receipt", "purchase_order_item_id"), name="unique_receipt_order_line"),
                ],
            },
        ),
    ]
