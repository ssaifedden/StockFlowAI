import time

from django.core.management.base import BaseCommand

from sales.sagas import process_due_sales_sagas


class Command(BaseCommand):
    help = "Resume due Sales order sagas and recover expired worker leases."

    def add_arguments(self, parser):
        parser.add_argument("--loop", action="store_true")
        parser.add_argument("--interval", type=float, default=3.0)
        parser.add_argument("--batch-size", type=int, default=50)

    def handle(self, *args, **options):
        interval = max(0.5, options["interval"])
        batch_size = max(1, min(options["batch_size"], 500))
        while True:
            processed = process_due_sales_sagas(batch_size=batch_size)
            if processed:
                self.stdout.write(f"Inspected {processed} due Sales saga(s).")
            if not options["loop"]:
                break
            time.sleep(interval)
