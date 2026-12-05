import uuid

import django.db.models.deletion
from django.db import migrations, models
import django.utils.timezone


class Migration(migrations.Migration):
    dependencies = [("documents", "0001_initial")]

    operations = [
        migrations.AlterField(
            model_name="document",
            name="status",
            field=models.CharField(
                choices=[
                    ("UPLOADED", "Uploaded"), ("QUEUED", "Queued"),
                    ("PROCESSING", "Processing"), ("NEEDS_REVIEW", "Needs review"),
                    ("VERIFIED", "Verified"), ("FAILED", "Failed"),
                    ("ARCHIVED", "Archived"),
                ],
                default="UPLOADED",
                max_length=16,
            ),
        ),
        migrations.CreateModel(
            name="DocumentExtraction",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("version", models.PositiveIntegerField()),
                ("status", models.CharField(choices=[
                    ("QUEUED", "Queued"), ("PROCESSING", "Processing"),
                    ("NEEDS_REVIEW", "Needs review"), ("VERIFIED", "Verified"),
                    ("FAILED", "Failed"), ("REJECTED", "Rejected"),
                ], db_index=True, default="QUEUED", max_length=20)),
                ("provider_key", models.CharField(default="mock", max_length=80)),
                ("provider_version", models.CharField(blank=True, max_length=80)),
                ("language", models.CharField(blank=True, max_length=20)),
                ("raw_text", models.TextField(blank=True)),
                ("error_code", models.CharField(blank=True, max_length=80)),
                ("error_message", models.CharField(blank=True, max_length=500)),
                ("requested_by", models.BigIntegerField()),
                ("started_at", models.DateTimeField(blank=True, null=True)),
                ("completed_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("document", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="extractions", to="documents.document")),
            ],
            options={"db_table": "document_extractions", "ordering": ["-version"]},
        ),
        migrations.AddConstraint(
            model_name="documentextraction",
            constraint=models.UniqueConstraint(fields=("document", "version"), name="unique_document_extraction_version"),
        ),
        migrations.AddIndex(
            model_name="documentextraction",
            index=models.Index(fields=["status", "created_at"], name="extract_status_created"),
        ),
        migrations.CreateModel(
            name="ExtractedField",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("field_key", models.CharField(max_length=100)),
                ("value", models.JSONField(blank=True, null=True)),
                ("confidence", models.DecimalField(blank=True, decimal_places=4, max_digits=5, null=True)),
                ("evidence", models.TextField(blank=True)),
                ("page_number", models.PositiveIntegerField(blank=True, null=True)),
                ("review_status", models.CharField(choices=[
                    ("PENDING", "Pending"), ("ACCEPTED", "Accepted"),
                    ("CORRECTED", "Corrected"), ("REJECTED", "Rejected"),
                ], default="PENDING", max_length=12)),
                ("reviewed_value", models.JSONField(blank=True, null=True)),
                ("reviewed_by", models.BigIntegerField(blank=True, null=True)),
                ("reviewed_at", models.DateTimeField(blank=True, null=True)),
                ("extraction", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="fields", to="documents.documentextraction")),
            ],
            options={"db_table": "extracted_document_fields"},
        ),
        migrations.AddConstraint(
            model_name="extractedfield",
            constraint=models.UniqueConstraint(fields=("extraction", "field_key"), name="unique_extracted_field_per_run"),
        ),
        migrations.CreateModel(
            name="DocumentOutboxEvent",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("event_type", models.CharField(max_length=100)),
                ("aggregate_id", models.UUIDField(db_index=True)),
                ("payload", models.JSONField(default=dict)),
                ("status", models.CharField(choices=[
                    ("PENDING", "Pending"), ("PROCESSING", "Processing"),
                    ("PUBLISHED", "Published"), ("DEAD", "Dead letter"),
                ], db_index=True, default="PENDING", max_length=12)),
                ("attempts", models.PositiveIntegerField(default=0)),
                ("available_at", models.DateTimeField()),
                ("locked_at", models.DateTimeField(blank=True, null=True)),
                ("published_at", models.DateTimeField(blank=True, null=True)),
                ("last_error", models.CharField(blank=True, max_length=500)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
            options={"db_table": "document_outbox_events"},
        ),
        migrations.AddIndex(
            model_name="documentoutboxevent",
            index=models.Index(fields=["status", "available_at"], name="doc_outbox_ready"),
        ),
    ]
