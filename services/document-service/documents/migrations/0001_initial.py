import uuid

import documents.models
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="Document",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("company_id", models.BigIntegerField(db_index=True)),
                ("document_type", models.CharField(choices=[
                    ("SUPPLIER_INVOICE", "Supplier invoice"),
                    ("EXPENSE_RECEIPT", "Expense receipt"),
                    ("DELIVERY_NOTE", "Delivery note"),
                    ("CUSTOMER_PURCHASE_ORDER", "Customer purchase order"),
                    ("CUSTOMER_INVOICE", "Customer invoice"),
                    ("CREDIT_NOTE", "Credit note"),
                    ("BANK_STATEMENT", "Bank statement"),
                    ("OTHER", "Other"),
                ], max_length=40)),
                ("original_filename", models.CharField(max_length=255)),
                ("file", models.FileField(upload_to=documents.models.document_upload_path)),
                ("detected_content_type", models.CharField(max_length=80)),
                ("size_bytes", models.PositiveBigIntegerField()),
                ("sha256", models.CharField(max_length=64)),
                ("status", models.CharField(choices=[("UPLOADED", "Uploaded"), ("ARCHIVED", "Archived")], default="UPLOADED", max_length=16)),
                ("notes", models.CharField(blank=True, max_length=500)),
                ("uploaded_by", models.BigIntegerField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"db_table": "documents", "ordering": ["-created_at"]},
        ),
        migrations.AddConstraint(
            model_name="document",
            constraint=models.UniqueConstraint(fields=("company_id", "sha256"), name="unique_document_checksum_per_company"),
        ),
        migrations.AddIndex(
            model_name="document",
            index=models.Index(fields=["company_id", "status", "-created_at"], name="doc_company_status_created"),
        ),
    ]
