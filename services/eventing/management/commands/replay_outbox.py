from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from eventing.models import OutboxEvent


class Command(BaseCommand):
    help = "Requeue one terminally failed outbox event for controlled replay."

    def add_arguments(self, parser):
        parser.add_argument("event_id", help="UUID of the dead-lettered outbox event.")

    def handle(self, *args, **options):
        try:
            event = OutboxEvent.objects.get(
                event_id=options["event_id"],
                published_at__isnull=True,
                dead_lettered_at__isnull=False,
            )
        except (OutboxEvent.DoesNotExist, ValidationError, ValueError):
            raise CommandError(
                "No dead-lettered, unpublished outbox event matches that event_id."
            )

        event.attempts = 0
        event.last_error = ""
        event.next_attempt_at = timezone.now()
        event.dead_lettered_at = None
        event.save(
            update_fields=[
                "attempts",
                "last_error",
                "next_attempt_at",
                "dead_lettered_at",
            ]
        )
        self.stdout.write(
            self.style.SUCCESS(
                f"Event {event.event_id} requeued for the next outbox worker run."
            )
        )
