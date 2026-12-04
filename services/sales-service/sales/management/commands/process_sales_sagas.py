import time

from django.core.management.base import BaseCommand
from django.db import models
from django.utils import timezone

from eventing.models import SagaExecution
from sales.sagas import execute_sales_order_saga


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
            now = timezone.now()
            due = (
                SagaExecution.objects.filter(
                    saga_type__in=["sales.order.confirm", "sales.order.cancel"]
                )
                .filter(
                    models.Q(status__in=[SagaExecution.Status.PENDING, SagaExecution.Status.RETRY], next_attempt_at__isnull=True)
                    | models.Q(status=SagaExecution.Status.RETRY, next_attempt_at__lte=now)
                    | models.Q(status=SagaExecution.Status.RUNNING, lease_expires_at__lte=now)
                )
                .order_by("created_at")
                .values_list("pk", flat=True)[:batch_size]
            )
            saga_ids = list(due)
            for saga_id in saga_ids:
                saga = execute_sales_order_saga(saga_id)
                self.stdout.write(f"{saga.saga_id}: {saga.status} (attempts={saga.attempts})")
            if not options["loop"]:
                break
            time.sleep(interval)
