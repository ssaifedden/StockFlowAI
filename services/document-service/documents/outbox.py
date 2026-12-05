"""Reliable, at-least-once dispatch from the document database outbox."""
import json
from datetime import timedelta
from urllib.parse import urlparse

import pika
from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from .models import DocumentOutboxEvent

QUEUE_NAME = "documents.extraction.requested.v1"
MAX_ATTEMPTS = 8
LEASE_SECONDS = 300


def _connection_parameters():
    if not settings.DOCUMENTS_RABBITMQ_PASSWORD:
        raise RuntimeError("DOCUMENTS_RABBITMQ_PASSWORD must be configured")
    credentials = pika.PlainCredentials(
        settings.DOCUMENTS_RABBITMQ_USER,
        settings.DOCUMENTS_RABBITMQ_PASSWORD,
    )
    return pika.ConnectionParameters(
        host=settings.DOCUMENTS_RABBITMQ_HOST,
        port=settings.DOCUMENTS_RABBITMQ_PORT,
        virtual_host=settings.DOCUMENTS_RABBITMQ_VHOST,
        credentials=credentials,
        heartbeat=60,
        blocked_connection_timeout=30,
    )


def publish_pending_events(*, batch_size=50):
    """Publish a bounded batch. Duplicate delivery is possible and consumers must be idempotent."""
    now = timezone.now()
    stale_before = now - timedelta(seconds=LEASE_SECONDS)

    with transaction.atomic():
        events = list(
            DocumentOutboxEvent.objects.select_for_update(skip_locked=True)
            .filter(
                Q(status=DocumentOutboxEvent.Status.PENDING, available_at__lte=now)
                | Q(status=DocumentOutboxEvent.Status.PROCESSING, locked_at__lt=stale_before)
            )
            .order_by("created_at")[:batch_size]
        )
        for event in events:
            event.status = DocumentOutboxEvent.Status.PROCESSING
            event.locked_at = now
            event.attempts += 1
            event.save(update_fields=("status", "locked_at", "attempts"))

    if not events:
        return {"claimed": 0, "published": 0, "retried": 0, "dead": 0}

    connection = None
    channel = None
    published = retried = dead = 0
    try:
        connection = pika.BlockingConnection(_connection_parameters())
        channel = connection.channel()
        channel.queue_declare(queue=QUEUE_NAME, durable=True)
        channel.confirm_delivery()

        for event in events:
            try:
                channel.basic_publish(
                    exchange="",
                    routing_key=QUEUE_NAME,
                    body=json.dumps(event.payload, separators=(",", ":")),
                    properties=pika.BasicProperties(
                        content_type="application/json",
                        delivery_mode=2,
                        message_id=str(event.id),
                        type=event.event_type,
                    ),
                    mandatory=True,
                )
                DocumentOutboxEvent.objects.filter(
                    pk=event.pk,
                    status=DocumentOutboxEvent.Status.PROCESSING,
                ).update(
                    status=DocumentOutboxEvent.Status.PUBLISHED,
                    published_at=timezone.now(),
                    locked_at=None,
                    last_error="",
                )
                published += 1
            except Exception as exc:
                is_dead = event.attempts >= MAX_ATTEMPTS
                delay = min(2 ** min(event.attempts, 10), 3600)
                DocumentOutboxEvent.objects.filter(pk=event.pk).update(
                    status=(
                        DocumentOutboxEvent.Status.DEAD
                        if is_dead else DocumentOutboxEvent.Status.PENDING
                    ),
                    available_at=timezone.now() + timedelta(seconds=delay),
                    locked_at=None,
                    last_error=str(exc)[:500],
                )
                if is_dead:
                    dead += 1
                else:
                    retried += 1
    finally:
        if connection and connection.is_open:
            connection.close()

    return {"claimed": len(events), "published": published, "retried": retried, "dead": dead}
