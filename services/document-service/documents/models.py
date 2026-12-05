import uuid
from pathlib import Path

from django.db import models


def document_upload_path(instance, filename):
    suffix = Path(filename).suffix.lower()
    return f"company-{instance.company_id}/{instance.pk}{suffix}"


class Document(models.Model):
    class DocumentType(models.TextChoices):
        SUPPLIER_INVOICE = "SUPPLIER_INVOICE", "Supplier invoice"
        EXPENSE_RECEIPT = "EXPENSE_RECEIPT", "Expense receipt"
        DELIVERY_NOTE = "DELIVERY_NOTE", "Delivery note"
        CUSTOMER_PURCHASE_ORDER = "CUSTOMER_PURCHASE_ORDER", "Customer purchase order"
        CUSTOMER_INVOICE = "CUSTOMER_INVOICE", "Customer invoice"
        CREDIT_NOTE = "CREDIT_NOTE", "Credit note"
        BANK_STATEMENT = "BANK_STATEMENT", "Bank statement"
        OTHER = "OTHER", "Other"

    class Status(models.TextChoices):
        UPLOADED = "UPLOADED", "Uploaded"
        QUEUED = "QUEUED", "Queued"
        PROCESSING = "PROCESSING", "Processing"
        NEEDS_REVIEW = "NEEDS_REVIEW", "Needs review"
        VERIFIED = "VERIFIED", "Verified"
        FAILED = "FAILED", "Failed"
        ARCHIVED = "ARCHIVED", "Archived"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company_id = models.BigIntegerField(db_index=True)
    document_type = models.CharField(max_length=40, choices=DocumentType.choices)
    original_filename = models.CharField(max_length=255)
    file = models.FileField(upload_to=document_upload_path)
    detected_content_type = models.CharField(max_length=80)
    size_bytes = models.PositiveBigIntegerField()
    sha256 = models.CharField(max_length=64)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.UPLOADED)
    notes = models.CharField(max_length=500, blank=True)
    uploaded_by = models.BigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "documents"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=("company_id", "sha256"),
                name="unique_document_checksum_per_company",
            )
        ]
        indexes = [
            models.Index(fields=("company_id", "status", "-created_at"), name="doc_company_status_created"),
        ]

    def __str__(self):
        return f"{self.document_type}:{self.original_filename}"


class DocumentExtraction(models.Model):
    """Versioned, provider-neutral extraction attempt for an immutable source document."""

    class Status(models.TextChoices):
        QUEUED = "QUEUED", "Queued"
        PROCESSING = "PROCESSING", "Processing"
        NEEDS_REVIEW = "NEEDS_REVIEW", "Needs review"
        VERIFIED = "VERIFIED", "Verified"
        FAILED = "FAILED", "Failed"
        REJECTED = "REJECTED", "Rejected"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    document = models.ForeignKey(Document, on_delete=models.PROTECT, related_name="extractions")
    version = models.PositiveIntegerField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.QUEUED, db_index=True)
    provider_key = models.CharField(max_length=80, default="mock")
    provider_version = models.CharField(max_length=80, blank=True)
    language = models.CharField(max_length=20, blank=True)
    raw_text = models.TextField(blank=True)
    error_code = models.CharField(max_length=80, blank=True)
    error_message = models.CharField(max_length=500, blank=True)
    requested_by = models.BigIntegerField()
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "document_extractions"
        ordering = ["-version"]
        constraints = [
            models.UniqueConstraint(fields=("document", "version"), name="unique_document_extraction_version"),
        ]
        indexes = [
            models.Index(fields=("status", "created_at"), name="extract_status_created"),
        ]


class ExtractedField(models.Model):
    """A field value with provenance; never writes to purchasing or inventory."""

    class ReviewStatus(models.TextChoices):
        PENDING = "PENDING", "Pending"
        ACCEPTED = "ACCEPTED", "Accepted"
        CORRECTED = "CORRECTED", "Corrected"
        REJECTED = "REJECTED", "Rejected"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    extraction = models.ForeignKey(DocumentExtraction, on_delete=models.CASCADE, related_name="fields")
    field_key = models.CharField(max_length=100)
    value = models.JSONField(null=True, blank=True)
    confidence = models.DecimalField(max_digits=5, decimal_places=4, null=True, blank=True)
    evidence = models.TextField(blank=True)
    page_number = models.PositiveIntegerField(null=True, blank=True)
    review_status = models.CharField(max_length=12, choices=ReviewStatus.choices, default=ReviewStatus.PENDING)
    reviewed_value = models.JSONField(null=True, blank=True)
    reviewed_by = models.BigIntegerField(null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "extracted_document_fields"
        constraints = [
            models.UniqueConstraint(fields=("extraction", "field_key"), name="unique_extracted_field_per_run"),
        ]


class DocumentOutboxEvent(models.Model):
    """Durable dispatch record committed atomically with extraction state changes."""

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        PROCESSING = "PROCESSING", "Processing"
        PUBLISHED = "PUBLISHED", "Published"
        DEAD = "DEAD", "Dead letter"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    event_type = models.CharField(max_length=100)
    aggregate_id = models.UUIDField(db_index=True)
    payload = models.JSONField(default=dict)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING, db_index=True)
    attempts = models.PositiveIntegerField(default=0)
    available_at = models.DateTimeField()
    locked_at = models.DateTimeField(null=True, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)
    last_error = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "document_outbox_events"
        indexes = [
            models.Index(fields=("status", "available_at"), name="doc_outbox_ready"),
        ]
