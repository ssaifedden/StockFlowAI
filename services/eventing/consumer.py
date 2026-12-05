import json
import logging

import pika
from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.module_loading import import_string

from .models import InboxEvent

logger = logging.getLogger(__name__)


def _load_handler():
    handler_path = getattr(settings, "EVENT_HANDLER", "")
    if not handler_path:
        raise RuntimeError("EVENT_HANDLER must point to a consumer handler.")
    return import_string(handler_path)


def process_delivery(body, handler=None):
    """Persist an event once per consumer and apply its local projection atomically."""
    envelope = json.loads(body)
    required = ("event_id", "event_type", "payload")
    if any(key not in envelope for key in required):
        raise ValueError("Event envelope is missing a required field.")
    if not isinstance(envelope["payload"], dict):
        raise ValueError("Event payload must be a JSON object.")

    consumer_name = settings.EVENT_CONSUMER_NAME
    event_id = envelope["event_id"]

    with transaction.atomic():
        try:
            # Isolate the uniqueness race in a savepoint so the outer
            # projection transaction remains usable after a duplicate.
            with transaction.atomic():
                inbox = InboxEvent.objects.create(
                    event_id=event_id,
                    consumer=consumer_name,
                    event_type=envelope["event_type"],
                    payload=envelope["payload"],
                )
        except IntegrityError:
            # A previously committed delivery is an acknowledged duplicate.
            return False

        active_handler = handler or _load_handler()
        active_handler(envelope["event_type"], envelope["payload"], envelope)
        inbox.processed_at = timezone.now()
        inbox.error = ""
        inbox.save(update_fields=["processed_at", "error"])
    return True


def _declare_topology(channel):
    exchange = settings.EVENT_EXCHANGE
    queue = settings.EVENT_QUEUE
    retry_queue = f"{queue}.retry"
    dead_exchange = f"{exchange}.dead"
    dead_queue = f"{queue}.dead"

    channel.exchange_declare(exchange=exchange, exchange_type="topic", durable=True)
    channel.exchange_declare(exchange=dead_exchange, exchange_type="direct", durable=True)
    channel.queue_declare(queue=dead_queue, durable=True)
    channel.queue_bind(
        exchange=dead_exchange,
        queue=dead_queue,
        routing_key=dead_queue,
    )
    channel.queue_declare(
        queue=retry_queue,
        durable=True,
        arguments={
            "x-message-ttl": settings.EVENT_RETRY_DELAY_MS,
            "x-dead-letter-exchange": exchange,
            # Without a fixed dead-letter routing key RabbitMQ preserves the
            # original event routing key when the retry TTL expires.
        },
    )
    channel.queue_declare(queue=queue, durable=True)
    for key in getattr(settings, "EVENT_ROUTING_KEYS", ["#"]):
        channel.queue_bind(exchange=exchange, queue=queue, routing_key=key)
    return queue, retry_queue, dead_exchange, dead_queue


def consume_forever():
    params = pika.URLParameters(settings.RABBITMQ_URL)
    connection = pika.BlockingConnection(params)
    channel = connection.channel()
    queue, retry_queue, dead_exchange, dead_queue = _declare_topology(channel)
    channel.confirm_delivery()
    channel.basic_qos(prefetch_count=1)

    def publish_then_ack(ch, method, properties, body, *, retry):
        headers = dict((properties.headers or {}) if properties else {})
        retry_count = int(headers.get("x-stockflow-retry-count", 0))
        headers["x-stockflow-retry-count"] = retry_count + 1 if retry else retry_count
        outgoing = pika.BasicProperties(
            delivery_mode=2,
            content_type=(properties.content_type if properties else None) or "application/json",
            message_id=properties.message_id if properties else None,
            correlation_id=properties.correlation_id if properties else None,
            headers=headers,
        )
        try:
            if retry:
                ch.basic_publish(
                    exchange="",
                    routing_key=retry_queue,
                    body=body,
                    properties=outgoing,
                    mandatory=True,
                )
            else:
                ch.basic_publish(
                    exchange=dead_exchange,
                    routing_key=dead_queue,
                    body=body,
                    properties=outgoing,
                    mandatory=True,
                )
        except Exception:
            logger.exception("Could not persist failed event to retry/dead-letter queue.")
            ch.basic_nack(delivery_tag=method.delivery_tag, requeue=True)
            return
        ch.basic_ack(delivery_tag=method.delivery_tag)

    def callback(ch, method, properties, body):
        try:
            process_delivery(body)
        except Exception:
            retry_count = int(((properties.headers or {}) if properties else {}).get(
                "x-stockflow-retry-count", 0
            ))
            max_attempts = settings.EVENT_MAX_RETRY_ATTEMPTS
            logger.exception(
                "Event processing failed (attempt %s of %s).",
                retry_count + 1,
                max_attempts,
            )
            publish_then_ack(
                ch,
                method,
                properties,
                body,
                retry=retry_count < max_attempts,
            )
            return
        ch.basic_ack(delivery_tag=method.delivery_tag)

    channel.basic_consume(queue=queue, on_message_callback=callback)
    logger.info(
        "Consuming %s from %s (max retries=%s, retry delay=%sms, DLQ=%s)",
        queue,
        settings.EVENT_EXCHANGE,
        settings.EVENT_MAX_RETRY_ATTEMPTS,
        settings.EVENT_RETRY_DELAY_MS,
        dead_queue,
    )
    try:
        channel.start_consuming()
    finally:
        if connection.is_open:
            connection.close()
