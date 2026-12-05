# Initial procurement schema.
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    initial = True
    dependencies = []

    operations = [
        migrations.CreateModel(
            name="PurchaseOrder",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("company_id", models.BigIntegerField(db_index=True)),
                ("supplier_id", models.BigIntegerField()),
                ("order_number", models.CharField(max_length=50)),
                ("status", models.CharField(choices=[("DRAFT", "Draft"), ("SUBMITTED", "Submitted"), ("APPROVED", "Approved"), ("PARTIALLY_RECEIVED", "Partially Received"), ("RECEIVED", "Received"), ("CANCELLED", "Cancelled")], default="DRAFT", max_length=24)),
                ("order_date", models.DateField()),
                ("expected_delivery_date", models.DateField(blank=True, null=True)),
                ("currency", models.CharField(default="MAD", max_length=3)),
                ("subtotal", models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                ("discount", models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                ("total", models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                ("notes", models.TextField(blank=True)),
                ("created_by", models.BigIntegerField(blank=True, null=True)),
                ("approved_by", models.BigIntegerField(blank=True, null=True)),
                ("approved_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={
                "db_table": "purchase_orders",
                "ordering": ["-created_at"],
                "indexes": [
                    models.Index(fields=["company_id", "status"], name="purchase_company_status_idx"),
                    models.Index(fields=["company_id", "order_date"], name="purchase_company_date_idx"),
                    models.Index(fields=["company_id", "supplier_id"], name="purchase_company_supplier_idx"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("company_id", "order_number"), name="unique_purchase_order_number_per_company"),
                    models.CheckConstraint(condition=models.Q(("subtotal__gte", 0)), name="purchase_order_subtotal_nonnegative"),
                    models.CheckConstraint(condition=models.Q(("discount__gte", 0)), name="purchase_order_discount_nonnegative"),
                    models.CheckConstraint(condition=models.Q(("total__gte", 0)), name="purchase_order_total_nonnegative"),
                ],
            },
        ),
        migrations.CreateModel(
            name="PurchaseOrderItem",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("product_id", models.BigIntegerField()),
                ("product_name", models.CharField(max_length=200)),
                ("sku", models.CharField(blank=True, max_length=100)),
                ("quantity", models.DecimalField(decimal_places=3, max_digits=14)),
                ("received_quantity", models.DecimalField(decimal_places=3, default=0, max_digits=14)),
                ("unit_cost", models.DecimalField(decimal_places=2, max_digits=14)),
                ("subtotal", models.DecimalField(decimal_places=2, max_digits=14)),
                ("order", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="items", to="purchases.purchaseorder")),
            ],
            options={
                "db_table": "purchase_order_items",
                "indexes": [models.Index(fields=["product_id"], name="purchase_item_product_idx")],
                "constraints": [
                    models.CheckConstraint(condition=models.Q(("quantity__gt", 0)), name="purchase_item_quantity_positive"),
                    models.CheckConstraint(condition=models.Q(("received_quantity__gte", 0)), name="purchase_item_received_nonnegative"),
                    models.CheckConstraint(condition=models.Q(("received_quantity__lte", models.F("quantity"))), name="purchase_item_received_lte_ordered"),
                    models.CheckConstraint(condition=models.Q(("unit_cost__gte", 0)), name="purchase_item_cost_nonnegative"),
                    models.CheckConstraint(condition=models.Q(("subtotal__gte", 0)), name="purchase_item_subtotal_nonnegative"),
                ],
            },
        ),
    ]
