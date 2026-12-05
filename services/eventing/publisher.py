import json
import logging
from datetime import timedelta

import pika
from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from .models import OutboxEvent

logger = logging.getLogger(__name__)


def publish_pending(batch_size=100):
    """Publish due outbox rows with bounded exponential retry backoff."""
    params = pika.URLParameters(settings.RABBITMQ_URL)
    connection = pika.BlockingConnection(params)
    published = 0
    try:
        channel = connection.channel()
        channel.exchange_declare(exchange=settings.EVENT_EXCHANGE, exchange_type="topic", durable=True)
        channel.queue_declare(queue="stockflow.events.archive", durable=True)
        channel.queue_bind(exchange=settings.EVENT_EXCHANGE, queue="stockflow.events.archive", routing_key="#")
        channel.queue_declare(queue="stockflow.reporting", durable=True)
        for key in ("sales.#", "purchases.#", "inventory.#"):
            channel.queue_bind(exchange=settings.EVENT_EXCHANGE, queue="stockflow.reporting", routing_key=key)
        # Declare the Audit Service queue up front so audit events published
        # before the audit consumer first starts are retained, not dropped.
        channel.queue_declare(queue="stockflow.audit", durable=True)
        channel.queue_bind(exchange=settings.EVENT_EXCHANGE, queue="stockflow.audit", routing_key="audit.#")
        channel.confirm_delivery()

        max_attempts = max(1, int(getattr(settings, "EVENT_OUTBOX_MAX_ATTEMPTS", 10)))
        base_delay = max(1, int(getattr(settings, "EVENT_OUTBOX_RETRY_BASE_SECONDS", 5)))
        now = timezone.now()

        # Keep row locks until broker confirmation so concurrent workers cannot
        # publish the same row. The batch is deliberately bounded.
        with transaction.atomic():
            rows = OutboxEvent.objects.select_for_update(skip_locked=True).filter(
                published_at__isnull=True,
                dead_lettered_at__isnull=True,
            ).filter(
                Q(next_attempt_at__isnull=True) | Q(next_attempt_at__lte=now)
            ).order_by("occurred_at")[:batch_size]

            for event in rows:
                body = json.dumps({
                    "event_id": str(event.event_id),
                    "event_type": event.event_type,
                    "aggregate_type": event.aggregate_type,
                    "aggregate_id": event.aggregate_id,
                    "occurred_at": event.occurred_at.isoformat(),
                    "payload": event.payload,
                }, default=str)
                try:
                    channel.basic_publish(
                        exchange=settings.EVENT_EXCHANGE,
                        routing_key=event.event_type,
                        body=body,
                        properties=pika.BasicProperties(
                            delivery_mode=2,
                            content_type="application/json",
                            message_id=str(event.event_id),
                        ),
                        mandatory=True,
                    )
                except Exception as exc:
                    event.attempts += 1
                    event.last_error = str(exc)[:4000]
                    if event.attempts >= max_attempts:
                        event.dead_lettered_at = timezone.now()
                        event.next_attempt_at = None
                        logger.error("Outbox event %s exhausted %s attempts.", event.event_id, max_attempts)
                    else:
                        delay = min(base_delay * (2 ** (event.attempts - 1)), 3600)
                        event.next_attempt_at = timezone.now() + timedelta(seconds=delay)
                    event.save(update_fields=["attempts", "last_error", "next_attempt_at", "dead_lettered_at"])
                    continue

                event.published_at = timezone.now()
                event.next_attempt_at = None
                event.last_error = ""
                event.save(update_fields=["published_at", "next_attempt_at", "last_error"])
                published += 1
    finally:
        if connection.is_open:
            connection.close()
    return published
