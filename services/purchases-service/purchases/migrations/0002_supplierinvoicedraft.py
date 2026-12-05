# Create a human-reviewed supplier invoice draft without posting financial or stock effects.
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("purchases", "0001_initial")]

    operations = [
        migrations.CreateModel(
            name="SupplierInvoiceDraft",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("company_id", models.BigIntegerField(db_index=True)),
                ("supplier_id", models.BigIntegerField()),
                ("source_document_id", models.UUIDField()),
                ("invoice_number", models.CharField(max_length=100)),
                ("invoice_date", models.DateField()),
                ("currency", models.CharField(default="MAD", max_length=3)),
                ("total", models.DecimalField(decimal_places=2, max_digits=14)),
                ("status", models.CharField(choices=[("DRAFT", "Draft"), ("REVIEWED", "Reviewed"), ("CANCELLED", "Cancelled")], default="DRAFT", max_length=16)),
                ("notes", models.TextField(blank=True)),
                ("created_by", models.BigIntegerField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={
                "db_table": "supplier_invoice_drafts",
                "ordering": ["-created_at"],
                "indexes": [
                    models.Index(fields=["company_id", "status"], name="supplier_inv_company_status"),
                    models.Index(fields=["company_id", "supplier_id"], name="supplier_inv_company_supplier"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("company_id", "supplier_id", "invoice_number"), name="unique_supplier_invoice_draft_number"),
                ],
            },
        ),
    ]
