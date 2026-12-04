import time
from django.core.management.base import BaseCommand
from purchases.sagas import process_due_purchase_sagas


class Command(BaseCommand):
    help = "Process and recover durable Purchases-to-Inventory sagas."

    def add_arguments(self, parser):
        parser.add_argument("--loop", action="store_true")
        parser.add_argument("--interval", type=float, default=15)
        parser.add_argument("--batch-size", type=int, default=100)

    def handle(self, *args, **options):
        while True:
            processed = process_due_purchase_sagas(batch_size=options["batch_size"])
            self.stdout.write(f"Processed {len(processed)} purchases saga(s).")
            if not options["loop"]:
                break
            time.sleep(max(options["interval"], 1))
