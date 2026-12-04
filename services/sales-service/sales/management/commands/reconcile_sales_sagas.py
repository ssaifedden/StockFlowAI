import logging

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from sales.models import SalesOrder
from sales.views import SalesOrderCancelAPIView, SalesOrderConfirmAPIView

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Retry Sales orders waiting for their Inventory saga step."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=100)

    def handle(self, *args, **options):
        limit = options["limit"]
        if limit < 1 or limit > 1000:
            self.stderr.write(self.style.ERROR("--limit must be between 1 and 1000."))
            return

        pending = list(
            SalesOrder.objects.filter(
                status__in=[
                    SalesOrder.Status.CONFIRMATION_PENDING,
                    SalesOrder.Status.CANCELLATION_PENDING,
                ]
            ).order_by("updated_at", "pk").values_list("pk", flat=True)[:limit]
        )

        confirmed = 0
        cancelled = 0
        failed = 0
        for order_id in pending:
            close_old_connections()
            try:
                order = SalesOrder.objects.get(pk=order_id)
                if order.status == SalesOrder.Status.CONFIRMATION_PENDING:
                    SalesOrderConfirmAPIView()._confirm_order(
                        order, order.company_id, order.created_by
                    )
                    confirmed += 1
                elif order.status == SalesOrder.Status.CANCELLATION_PENDING:
                    SalesOrderCancelAPIView()._cancel_order(
                        order, order.company_id, order.created_by
                    )
                    cancelled += 1
            except SalesOrder.DoesNotExist:
                continue
            except Exception:
                failed += 1
                logger.exception("Could not reconcile Sales saga for order %s.", order_id)

        self.stdout.write(
            self.style.SUCCESS(
                f"Sales saga reconciliation finished: {confirmed} confirmed, "
                f"{cancelled} cancelled, {failed} still pending/failed."
            )
        )
