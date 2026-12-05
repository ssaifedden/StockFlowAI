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
