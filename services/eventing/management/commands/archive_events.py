import base64
import json
import logging
import os
from pathlib import Path

import pika
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = (
        "Persist every event from the durable archive queue to append-only JSONL "
        "files. A broker delivery is acknowledged only after fsync succeeds."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--path",
            default="/var/lib/stockflow/archive/events.jsonl",
            help="Persistent JSONL archive path",
        )
        parser.add_argument(
            "--queue",
            default="stockflow.events.archive",
            help="Durable RabbitMQ archive queue",
        )

    def handle(self, *args, **options):
        archive_path = Path(options["path"])
        invalid_path = archive_path.with_suffix(archive_path.suffix + ".invalid.jsonl")
        try:
            archive_path.parent.mkdir(parents=True, exist_ok=True)
            invalid_path.parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise CommandError(f"Cannot create archive directory: {exc}") from exc

        params = pika.URLParameters(settings.RABBITMQ_URL)
        connection = pika.BlockingConnection(params)
        try:
            channel = connection.channel()
            channel.exchange_declare(
                exchange=settings.EVENT_EXCHANGE,
                exchange_type="topic",
                durable=True,
            )
            channel.queue_declare(queue=options["queue"], durable=True)
            channel.queue_bind(
                exchange=settings.EVENT_EXCHANGE,
                queue=options["queue"],
                routing_key="#",
            )
            channel.confirm_delivery()
            channel.basic_qos(prefetch_count=1)

            def append_and_sync(path, record):
                encoded = (
                    json.dumps(record, ensure_ascii=False, separators=(",", ":"), default=str)
                    + "\\n"
                ).encode("utf-8")
                # One archive worker owns this file. O_APPEND prevents accidental
                # overwrite; fsync makes the record durable before broker ack.
                descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
                try:
                    with os.fdopen(descriptor, "ab", closefd=False) as stream:
                        stream.write(encoded)
                        stream.flush()
                        os.fsync(stream.fileno())
                finally:
                    os.close(descriptor)

            def callback(ch, method, properties, body):
                try:
                    envelope = json.loads(body.decode("utf-8"))
                    if not isinstance(envelope, dict):
                        raise ValueError("event envelope must be a JSON object")
                    required = ("event_id", "event_type", "occurred_at", "payload")
                    missing = [key for key in required if key not in envelope]
                    if missing:
                        raise ValueError("missing envelope fields: " + ", ".join(missing))
                    if not isinstance(envelope["payload"], dict):
                        raise ValueError("payload must be a JSON object")
                    append_and_sync(archive_path, envelope)
                except (UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError) as exc:
                    # Keep malformed deliveries for forensic repair instead of
                    # endlessly requeueing them or silently discarding them.
                    append_and_sync(
                        invalid_path,
                        {
                            "archive_error": str(exc),
                            "raw_base64": base64.b64encode(body).decode("ascii"),
                            "message_id": getattr(properties, "message_id", None),
                        },
                    )
                except OSError:
                    logger.exception("Archive disk write failed; requeueing delivery.")
                    ch.basic_nack(delivery_tag=method.delivery_tag, requeue=True)
                    return
                ch.basic_ack(delivery_tag=method.delivery_tag)

            channel.basic_consume(queue=options["queue"], on_message_callback=callback)
            self.stdout.write(
                self.style.SUCCESS(
                    f"Archiving {options['queue']} to {archive_path}; invalid envelopes to {invalid_path}"
                )
            )
            channel.start_consuming()
        except KeyboardInterrupt:
            self.stdout.write(self.style.WARNING("Archive worker stopped."))
        finally:
            if connection.is_open:
                connection.close()
