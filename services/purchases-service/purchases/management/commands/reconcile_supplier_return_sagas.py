import logging
from types import SimpleNamespace

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from purchases.models import SupplierReturn
from purchases.views import SupplierReturnApproveAPIView

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Retry pending supplier returns whose Inventory saga step may not have completed."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=100)

    def handle(self, *args, **options):
        limit = options["limit"]
        if limit < 1 or limit > 1000:
            self.stderr.write(self.style.ERROR("--limit must be between 1 and 1000."))
            return

        pending = list(
            SupplierReturn.objects.filter(
                status=SupplierReturn.Status.PENDING_APPROVAL
            ).order_by("created_at", "pk").values_list(
                "pk", "order_id", "company_id", "created_by"
            )[:limit]
        )

        completed = 0
        failed = 0
        for return_id, order_id, company_id, created_by in pending:
            close_old_connections()
            try:
                # Reuse the approval workflow and its stable Inventory
                # idempotency key so a retry cannot post stock twice.
                request = SimpleNamespace(
                    user=SimpleNamespace(company_id=company_id, id=created_by)
                )
                response = SupplierReturnApproveAPIView().post(
                    request, pk=order_id, return_id=return_id
                )
                if response.status_code < 400:
                    completed += 1
                else:
                    failed += 1
                    logger.warning(
                        "Supplier return %s reconciliation returned HTTP %s.",
                        return_id,
                        response.status_code,
                    )
            except SupplierReturn.DoesNotExist:
                continue
            except Exception:
                failed += 1
                logger.exception(
                    "Could not reconcile supplier return saga %s.", return_id
                )

        self.stdout.write(
            self.style.SUCCESS(
                f"Supplier-return saga reconciliation finished: "
                f"{completed} completed, {failed} still pending/failed."
            )
        )
