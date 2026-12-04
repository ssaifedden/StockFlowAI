import json
import logging
from django.utils.module_loading import import_string

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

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


def consume_forever():
    import pika

    params = pika.URLParameters(settings.RABBITMQ_URL)
    connection = pika.BlockingConnection(params)
    channel = connection.channel()
    exchange = settings.EVENT_EXCHANGE
    queue = settings.EVENT_QUEUE
    channel.exchange_declare(exchange=exchange, exchange_type="topic", durable=True)
    channel.queue_declare(queue=queue, durable=True)
    routing_keys = getattr(settings, "EVENT_ROUTING_KEYS", ["#"])
    for key in routing_keys:
        channel.queue_bind(exchange=exchange, queue=queue, routing_key=key)
    channel.basic_qos(prefetch_count=1)

    def callback(ch, method, properties, body):
        try:
            process_delivery(body)
        except Exception:
            logger.exception("Event processing failed; message will be requeued.")
            ch.basic_nack(delivery_tag=method.delivery_tag, requeue=True)
            return
        ch.basic_ack(delivery_tag=method.delivery_tag)

    channel.basic_consume(queue=queue, on_message_callback=callback)
    logger.info("Consuming %s from %s", queue, exchange)
    try:
        channel.start_consuming()
    finally:
        if connection.is_open:
            connection.close()
