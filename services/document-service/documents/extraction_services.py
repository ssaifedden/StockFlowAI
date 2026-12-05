"""Application services for extraction lifecycle transitions."""
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import Document, DocumentExtraction, DocumentOutboxEvent


@transaction.atomic
def enqueue_document_extraction(*, document_id, company_id: int, requested_by: int) -> DocumentExtraction:
    """Create an extraction version and outbox event in one database transaction."""
    document = Document.objects.select_for_update().get(
        pk=document_id,
        company_id=company_id,
    )
    if document.status == Document.Status.ARCHIVED:
        raise ValueError("Archived documents cannot be processed.")

    latest_version = (
        DocumentExtraction.objects.filter(document=document)
        .order_by("-version")
        .values_list("version", flat=True)
        .first()
    )
    extraction = DocumentExtraction.objects.create(
        document=document,
        version=(latest_version or 0) + 1,
        status=DocumentExtraction.Status.QUEUED,
        provider_key=settings.DOCUMENT_EXTRACTION_PROVIDER,
        requested_by=requested_by,
    )
    document.status = Document.Status.QUEUED
    document.save(update_fields=("status", "updated_at"))

    DocumentOutboxEvent.objects.create(
        event_type="documents.extraction.requested.v1",
        aggregate_id=extraction.id,
        payload={
            "extraction_id": str(extraction.id),
            "document_id": str(document.id),
            "company_id": document.company_id,
            "version": extraction.version,
        },
        status=DocumentOutboxEvent.Status.PENDING,
        available_at=timezone.now(),
    )
    return extraction
