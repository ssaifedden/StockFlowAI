"""RabbitMQ consumer for document extraction proposals."""
import json
import logging

import pika
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from documents.extraction_providers import get_extraction_provider
from documents.models import Document, DocumentExtraction, ExtractedField
from documents.outbox import QUEUE_NAME

logger = logging.getLogger(__name__)


def handle_extraction_message(payload):
    extraction_id = payload.get("extraction_id")
    document_id = payload.get("document_id")
    company_id = payload.get("company_id")
    if not extraction_id or not document_id or not company_id:
        raise ValueError("Message is missing extraction_id, document_id, or company_id")

    # Keep the row lock and transaction through provider execution. If the worker
    # crashes, the transaction rolls back and RabbitMQ can safely redeliver.
    with transaction.atomic():
        extraction = (
            DocumentExtraction.objects.select_for_update()
            .select_related("document")
            .get(pk=extraction_id, document_id=document_id, document__company_id=company_id)
        )
        if extraction.status in (
            DocumentExtraction.Status.NEEDS_REVIEW,
            DocumentExtraction.Status.VERIFIED,
            DocumentExtraction.Status.REJECTED,
            DocumentExtraction.Status.FAILED,
        ):
            return "duplicate"

        document = extraction.document
        if document.status == Document.Status.ARCHIVED:
            extraction.status = DocumentExtraction.Status.REJECTED
            extraction.error_code = "DOCUMENT_ARCHIVED"
            extraction.error_message = "Archived source documents cannot be processed."
            extraction.completed_at = timezone.now()
            extraction.save(update_fields=(
                "status", "error_code", "error_message", "completed_at"
            ))
            return "rejected"

        extraction.status = DocumentExtraction.Status.PROCESSING
        extraction.started_at = timezone.now()
        extraction.save(update_fields=("status", "started_at"))
        document.status = Document.Status.PROCESSING
        document.save(update_fields=("status", "updated_at"))

        try:
            output = get_extraction_provider(extraction.provider_key).extract(
                file_path=document.file.path,
                content_type=document.detected_content_type,
                exclude_ice=_own_ice(company_id),
            )
        except Exception as exc:
            extraction.status = DocumentExtraction.Status.FAILED
            extraction.error_code = "PROVIDER_ERROR"
            extraction.error_message = str(exc)[:500]
            extraction.completed_at = timezone.now()
            extraction.save(update_fields=(
                "status", "error_code", "error_message", "completed_at"
            ))
            document.status = Document.Status.FAILED
            document.save(update_fields=("status", "updated_at"))
            logger.exception("Document extraction failed: %s", extraction_id)
            return "failed"

        extraction.provider_version = output.provider_version
        extraction.language = output.language
        extraction.raw_text = output.raw_text
        extraction.status = DocumentExtraction.Status.NEEDS_REVIEW
        extraction.completed_at = timezone.now()
        extraction.save(update_fields=(
            "provider_version", "language", "raw_text", "status", "completed_at"
        ))
        for item in output.fields:
            ExtractedField.objects.update_or_create(
                extraction=extraction,
                field_key=item.key,
                defaults={
                    "value": item.value,
                    "confidence": item.confidence,
                    "evidence": item.evidence,
                    "page_number": item.page_number,
                    "review_status": ExtractedField.ReviewStatus.PENDING,
                },
            )
        document.status = Document.Status.NEEDS_REVIEW
        document.save(update_fields=("status", "updated_at"))
    return "processed"

def _own_ice(company_id):
    """The buyer's ICE, so OCR does not propose it as the supplier's. Best effort: () if Auth is unreachable."""
    import json
    import urllib.request

    from django.conf import settings

    if not settings.AUTH_SERVICE_SHARED_SECRET:
        return ()
    request = urllib.request.Request(
        f"{settings.AUTH_SERVICE_URL}/api/auth/internal/company/{int(company_id)}/",
        headers={"X-Service-Token": settings.AUTH_SERVICE_SHARED_SECRET},
    )
    try:
        with urllib.request.urlopen(request, timeout=3) as response:
            ice = json.loads(response.read().decode()).get("ice")
    except Exception:
        logger.warning("Could not read company %s from Auth; supplier ICE may be the buyer's.", company_id)
        return ()
    return (ice,) if ice else ()


class Command(BaseCommand):
    help = "Consume durable document extraction requests and create review proposals."

    def handle(self, *args, **options):
        if not settings.DOCUMENTS_RABBITMQ_PASSWORD:
            raise CommandError("DOCUMENTS_RABBITMQ_PASSWORD must be configured")
        credentials = pika.PlainCredentials(
            settings.DOCUMENTS_RABBITMQ_USER,
            settings.DOCUMENTS_RABBITMQ_PASSWORD,
        )
        parameters = pika.ConnectionParameters(
            host=settings.DOCUMENTS_RABBITMQ_HOST,
            port=settings.DOCUMENTS_RABBITMQ_PORT,
            virtual_host=settings.DOCUMENTS_RABBITMQ_VHOST,
            credentials=credentials,
            heartbeat=60,
            blocked_connection_timeout=30,
        )
        try:
            connection = pika.BlockingConnection(parameters)
            channel = connection.channel()
            channel.queue_declare(queue=QUEUE_NAME, durable=True)
            channel.basic_qos(prefetch_count=1)

            def callback(ch, method, properties, body):
                try:
                    payload = json.loads(body.decode("utf-8"))
                    outcome = handle_extraction_message(payload)
                    ch.basic_ack(delivery_tag=method.delivery_tag)
                    self.stdout.write(f"Extraction message {outcome}")
                except (ValueError, DocumentExtraction.DoesNotExist):
                    logger.exception("Discarding invalid or unresolvable extraction message")
                    ch.basic_ack(delivery_tag=method.delivery_tag)
                except Exception:
                    logger.exception("Transient extraction message failure; requeueing")
                    ch.basic_nack(delivery_tag=method.delivery_tag, requeue=True)

            channel.basic_consume(queue=QUEUE_NAME, on_message_callback=callback)
            self.stdout.write(self.style.SUCCESS("Document extraction worker started."))
            channel.start_consuming()
        except KeyboardInterrupt:
            self.stdout.write("Stopping document extraction worker.")
        except Exception as exc:
            raise CommandError(f"Document extraction worker failed: {exc}") from exc
        finally:
            if "connection" in locals() and connection.is_open:
                connection.close()
