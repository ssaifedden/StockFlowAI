import time

from django.core.management.base import BaseCommand, CommandError

from documents.outbox import publish_pending_events


class Command(BaseCommand):
    help = "Continuously publish committed document outbox events to RabbitMQ."

    def add_arguments(self, parser):
        parser.add_argument("--poll-interval", type=float, default=1.0)
        parser.add_argument("--batch-size", type=int, default=50)

    def handle(self, *args, **options):
        interval = options["poll_interval"]
        batch_size = options["batch_size"]
        if interval < 0.2:
            raise CommandError("--poll-interval must be at least 0.2 seconds")
        if not 1 <= batch_size <= 500:
            raise CommandError("--batch-size must be between 1 and 500")

        self.stdout.write(self.style.SUCCESS("Document outbox dispatcher started."))
        try:
            while True:
                result = publish_pending_events(batch_size=batch_size)
                if result["claimed"]:
                    self.stdout.write(
                        ", ".join(f"{key}={value}" for key, value in result.items())
                    )
                time.sleep(interval)
        except KeyboardInterrupt:
            self.stdout.write("Stopping document outbox dispatcher.")
