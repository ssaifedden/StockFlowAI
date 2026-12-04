# Generated for sales invoicing and payments.
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("sales", "0002_alter_salesorder_status")]

    operations = [
        migrations.CreateModel(
            name="InvoiceSequence",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("company_id", models.BigIntegerField()),
                ("last_number", models.PositiveBigIntegerField(default=0)),
            ],
            options={
                "db_table": "sales_invoice_sequences",
                "constraints": [models.UniqueConstraint(fields=("company_id",), name="unique_invoice_sequence_company")],
            },
        ),
        migrations.CreateModel(
            name="SalesInvoice",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("company_id", models.BigIntegerField(db_index=True)),
                ("customer_id", models.BigIntegerField(db_index=True)),
                ("invoice_number", models.CharField(max_length=50)),
                ("status", models.CharField(choices=[("DRAFT", "Draft"), ("ISSUED", "Issued"), ("PARTIALLY_PAID", "Partially paid"), ("PAID", "Paid"), ("VOID", "Void")], default="DRAFT", max_length=20)),
                ("currency", models.CharField(default="MAD", max_length=3)),
                ("customer_name", models.CharField(max_length=255)),
                ("customer_email", models.EmailField(blank=True, max_length=254)),
                ("issue_date", models.DateField(blank=True, null=True)),
                ("due_date", models.DateField(blank=True, null=True)),
                ("subtotal", models.DecimalField(decimal_places=2, max_digits=14)),
                ("discount", models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                ("tax_total", models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                ("total", models.DecimalField(decimal_places=2, max_digits=14)),
                ("amount_paid", models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                ("notes", models.TextField(blank=True)),
                ("issued_at", models.DateTimeField(blank=True, null=True)),
                ("created_by", models.BigIntegerField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("order", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="invoices", to="sales.salesorder")),
            ],
            options={
                "db_table": "sales_invoices",
                "indexes": [models.Index(fields=["company_id", "status"], name="sales_inv_company_status_idx"), models.Index(fields=["company_id", "issue_date"], name="sales_inv_company_date_idx"), models.Index(fields=["company_id", "customer_id"], name="sales_inv_company_customer_idx")],
                "constraints": [
                    models.UniqueConstraint(fields=("company_id", "invoice_number"), name="unique_invoice_number_company"),
                    models.CheckConstraint(condition=models.Q(("subtotal__gte", 0)), name="invoice_subtotal_nonnegative"),
                    models.CheckConstraint(condition=models.Q(("discount__gte", 0)), name="invoice_discount_nonnegative"),
                    models.CheckConstraint(condition=models.Q(("tax_total__gte", 0)), name="invoice_tax_nonnegative"),
                    models.CheckConstraint(condition=models.Q(("total__gte", 0)), name="invoice_total_nonnegative"),
                    models.CheckConstraint(condition=models.Q(("amount_paid__gte", 0)), name="invoice_amount_paid_nonnegative"),
                    models.CheckConstraint(condition=models.Q(("amount_paid__lte", models.F("total"))), name="invoice_paid_lte_total"),
                ],
            },
        ),
        migrations.CreateModel(
            name="SalesInvoiceItem",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("product_id", models.BigIntegerField()),
                ("product_name", models.CharField(max_length=255)),
                ("sku", models.CharField(blank=True, max_length=100)),
                ("quantity", models.DecimalField(decimal_places=3, max_digits=14)),
                ("unit_price", models.DecimalField(decimal_places=2, max_digits=14)),
                ("subtotal", models.DecimalField(decimal_places=2, max_digits=14)),
                ("invoice", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="items", to="sales.salesinvoice")),
            ],
            options={
                "db_table": "sales_invoice_items",
                "constraints": [
                    models.CheckConstraint(condition=models.Q(("quantity__gt", 0)), name="invoice_item_quantity_positive"),
                    models.CheckConstraint(condition=models.Q(("unit_price__gte", 0)), name="invoice_item_price_nonnegative"),
                    models.CheckConstraint(condition=models.Q(("subtotal__gte", 0)), name="invoice_item_subtotal_nonnegative"),
                ],
            },
        ),
        migrations.CreateModel(
            name="InvoicePayment",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("company_id", models.BigIntegerField(db_index=True)),
                ("amount", models.DecimalField(decimal_places=2, max_digits=14)),
                ("method", models.CharField(choices=[("CASH", "Cash"), ("BANK_TRANSFER", "Bank transfer"), ("CARD", "Card"), ("CHEQUE", "Cheque"), ("OTHER", "Other")], max_length=20)),
                ("reference", models.CharField(blank=True, max_length=100)),
                ("idempotency_key", models.CharField(max_length=100)),
                ("received_at", models.DateTimeField()),
                ("recorded_by", models.BigIntegerField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("invoice", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="payments", to="sales.salesinvoice")),
            ],
            options={
                "db_table": "sales_invoice_payments",
                "indexes": [models.Index(fields=["company_id", "received_at"], name="sales_pay_company_received_idx")],
                "constraints": [
                    models.UniqueConstraint(fields=("company_id", "idempotency_key"), name="unique_payment_idempotency_company"),
                    models.CheckConstraint(condition=models.Q(("amount__gt", 0)), name="invoice_payment_amount_positive"),
                ],
            },
        ),
    ]
