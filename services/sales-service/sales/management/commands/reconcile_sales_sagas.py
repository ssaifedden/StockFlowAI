from django.core.management.base import BaseCommand

from sales.sagas import process_due_sales_sagas


class Command(BaseCommand):
    help = "Compatibility alias for the durable Sales saga recovery worker."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=100)

    def handle(self, *args, **options):
        limit = options["limit"]
        if limit < 1 or limit > 1000:
            self.stderr.write(self.style.ERROR("--limit must be between 1 and 1000."))
            return
        processed = process_due_sales_sagas(batch_size=limit)
        self.stdout.write(self.style.SUCCESS(
            f"Durable Sales saga recovery inspected {processed} due saga(s)."
        ))
