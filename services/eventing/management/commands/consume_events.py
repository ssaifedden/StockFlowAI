from django.core.management.base import BaseCommand, CommandError

from eventing.consumer import consume_forever


class Command(BaseCommand):
    help = "Consume RabbitMQ events using the configured idempotent Inbox handler."

    def handle(self, *args, **options):
        try:
            consume_forever()
        except KeyboardInterrupt:
            self.stdout.write(self.style.WARNING("Event consumer stopped."))
        except Exception as exc:
            raise CommandError(str(exc)) from exc
