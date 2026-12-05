from django.core.management.base import BaseCommand, CommandError

from documents.outbox import publish_pending_events


class Command(BaseCommand):
    help = "Publish pending document extraction events to durable RabbitMQ queues."

    def add_arguments(self, parser):
        parser.add_argument("--batch-size", type=int, default=50)

    def handle(self, *args, **options):
        batch_size = options["batch_size"]
        if not 1 <= batch_size <= 500:
            raise CommandError("--batch-size must be between 1 and 500")
        try:
            result = publish_pending_events(batch_size=batch_size)
        except Exception as exc:
            raise CommandError(f"Outbox dispatch failed: {exc}") from exc
        self.stdout.write(self.style.SUCCESS(
            "Outbox dispatch: "
            + ", ".join(f"{key}={value}" for key, value in result.items())
        ))
