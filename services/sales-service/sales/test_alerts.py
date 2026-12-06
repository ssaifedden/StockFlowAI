from datetime import timedelta
from decimal import Decimal

from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from eventing.models import SagaExecution
from sales.models import SalesInvoice, SalesOrder
from stockflow_common.authentication import Principal


def client_for(company_id, permissions=("VIEW_INVOICES", "MANAGE_SALES")):
    client = APIClient()
    client.force_authenticate(user=Principal(5, company_id, "u@example.test", "U", ("MANAGER",), frozenset(permissions)))
    return client


class SalesAlertTests(TestCase):
    """GET /api/sales/alerts/: overdue invoices and failed or stuck order sagas."""

    def setUp(self):
        today = timezone.localdate()
        self.order = SalesOrder.objects.create(company_id=1, customer_id=9, order_number="SO-1", created_by=7)

        def invoice(number, status, due_in_days, paid="0.00", company_id=1):
            return SalesInvoice.objects.create(
                company_id=company_id, order=self.order, customer_id=9, invoice_number=number, status=status,
                customer_name="Client Test", issue_date=today - timedelta(days=60),
                due_date=today + timedelta(days=due_in_days) if due_in_days is not None else None,
                subtotal=Decimal("1000.00"), tax_total=Decimal("200.00"), total=Decimal("1200.00"),
                amount_paid=Decimal(paid),
            )

        self.very_late = invoice("F-1", SalesInvoice.Status.ISSUED, -45)
        self.late = invoice("F-2", SalesInvoice.Status.PARTIALLY_PAID, -3, paid="200.00")
        invoice("F-3", SalesInvoice.Status.ISSUED, 5)           # not due yet
        invoice("F-4", SalesInvoice.Status.PAID, -10, "1200.00")  # paid
        invoice("F-5", SalesInvoice.Status.VOID, -10)            # void
        invoice("F-6", SalesInvoice.Status.ISSUED, None)         # no due date
        invoice("F-7", SalesInvoice.Status.ISSUED, -10, company_id=2)

        def saga(key, status, attempts=0, minutes_ago=0, company_id=1):
            row = SagaExecution.objects.create(
                saga_type="sales_order.confirm", aggregate_type="sales_order", aggregate_id=key,
                company_id=company_id, idempotency_key=key, status=status, attempts=attempts, last_error="x" * 500,
            )
            SagaExecution.objects.filter(pk=row.pk).update(updated_at=timezone.now() - timedelta(minutes=minutes_ago))
            return row

        self.failed = saga("s1", SagaExecution.Status.FAILED, 5)
        self.retrying = saga("s2", SagaExecution.Status.RETRY, 3)
        self.stalled = saga("s3", SagaExecution.Status.RUNNING, 1, minutes_ago=30)
        saga("s4", SagaExecution.Status.RETRY, 1)            # still retrying normally
        saga("s5", SagaExecution.Status.RUNNING, 1)          # recent
        saga("s6", SagaExecution.Status.COMPLETED, 1)
        saga("s7", SagaExecution.Status.FAILED, 1, company_id=2)

    def test_overdue_invoices_with_severity_and_outstanding(self):
        alerts = client_for(1, ("VIEW_INVOICES",)).get("/api/sales/alerts/").data["alerts"]
        self.assertEqual([a["data"]["invoice_number"] for a in alerts], ["F-1", "F-2"])
        very_late, late = alerts
        self.assertEqual((very_late["severity"], very_late["data"]["days_overdue"]), ("HIGH", 45))
        self.assertEqual((late["severity"], late["data"]["outstanding"]), ("MEDIUM", "1000.00"))
        self.assertEqual(late["link"], "/payments")

    def test_sagas_only_for_manage_sales(self):
        alerts = client_for(1).get("/api/sales/alerts/").data["alerts"]
        by_type = {}
        for item in alerts:
            by_type.setdefault(item["type"], []).append(item)
        self.assertEqual([a["id"] for a in by_type["FAILED_SAGA"]], [f"saga-{self.failed.saga_id}"])
        self.assertEqual(len(by_type["FAILED_SAGA"][0]["data"]["last_error"]), 200)
        self.assertEqual(
            {a["data"]["aggregate_id"] for a in by_type["STUCK_SAGA"]}, {"s2", "s3"},
        )
        self.assertEqual([a["severity"] for a in alerts][:2], ["HIGH", "HIGH"])  # F-1 and the failed saga lead

    def test_permissions(self):
        self.assertEqual(client_for(1, ("VIEW_SALES",)).get("/api/sales/alerts/").status_code, 403)
        self.assertEqual(APIClient().get("/api/sales/alerts/").status_code, 401)

    @override_settings(SERVICE_SHARED_SECRET="digest-secret", AUTH_SERVICE_SHARED_SECRET="digest-secret")
    def test_internal_route_includes_sagas(self):
        url = "/api/sales/internal/alerts/"
        self.assertEqual(APIClient().get(url, {"company_id": 1}).status_code, 403)
        data = APIClient().get(url, {"company_id": 1}, HTTP_X_SERVICE_TOKEN="digest-secret").data
        self.assertEqual(data["count"], 5)
