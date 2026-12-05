import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("purchases", "0009_purchase_vat_snapshots")]
    operations = [
        migrations.AddField(
            model_name="supplierinvoicedraft",
            name="purchase_order",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="supplier_invoice_drafts", to="purchases.purchaseorder"),
        ),
        migrations.CreateModel(
            name="SupplierInvoiceDraftLine",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("line_number", models.PositiveIntegerField()),
                ("description", models.CharField(max_length=500)),
                ("product_id", models.BigIntegerField(blank=True, null=True)),
                ("purchase_order_item_id", models.BigIntegerField(blank=True, null=True)),
                ("quantity", models.DecimalField(decimal_places=3, max_digits=14)),
                ("unit_price", models.DecimalField(decimal_places=2, max_digits=14)),
                ("tax_rate", models.DecimalField(decimal_places=2, default=0, max_digits=5)),
                ("tax_amount", models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                ("line_total", models.DecimalField(decimal_places=2, max_digits=14)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("draft", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="lines", to="purchases.supplierinvoicedraft")),
            ],
            options={"db_table": "supplier_invoice_draft_lines", "ordering": ["line_number"]},
        ),
        migrations.AddConstraint(model_name="supplierinvoicedraftline", constraint=models.UniqueConstraint(fields=("draft", "line_number"), name="unique_supplier_invoice_line_number")),
        migrations.AddConstraint(model_name="supplierinvoicedraftline", constraint=models.CheckConstraint(condition=models.Q(("quantity__gt", 0)), name="supplier_invoice_line_quantity_positive")),
        migrations.AddConstraint(model_name="supplierinvoicedraftline", constraint=models.CheckConstraint(condition=models.Q(("unit_price__gte", 0)), name="supplier_invoice_line_price_nonnegative")),
        migrations.AddConstraint(model_name="supplierinvoicedraftline", constraint=models.CheckConstraint(condition=models.Q(("tax_rate__gte", 0), ("tax_rate__lte", 100)), name="supplier_invoice_line_tax_rate_range")),
    ]
