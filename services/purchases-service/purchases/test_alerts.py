from datetime import date, timedelta
from decimal import Decimal

from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from eventing.models import SagaExecution
from purchases.models import SupplierInvoiceDraft
from stockflow_common.authentication import Principal


def client_for(company_id, permissions=("VIEW_PURCHASES",)):
    client = APIClient()
    client.force_authenticate(user=Principal(5, company_id, "u@example.test", "U", ("MANAGER",), frozenset(permissions)))
    return client


class PurchasesAlertTests(TestCase):
    """GET /api/purchases/alerts/: supplier invoices waiting for review, and purchase sagas."""

    def setUp(self):
        def draft(number, status=SupplierInvoiceDraft.Status.DRAFT, age_days=0, company_id=1):
            row = SupplierInvoiceDraft.objects.create(
                company_id=company_id, supplier_id=91, source_document_id="12345678-1234-5678-1234-567812345678",
                invoice_number=number, invoice_date=date(2026, 12, 1), currency="MAD", total=Decimal("1200.00"),
                status=status, created_by=22,
            )
            SupplierInvoiceDraft.objects.filter(pk=row.pk).update(created_at=timezone.now() - timedelta(days=age_days))
            return row

        self.old = draft("OLD-1", age_days=10)
        self.new = draft("NEW-1", age_days=1)
        draft("DONE-1", SupplierInvoiceDraft.Status.REVIEWED)
        draft("B-1", company_id=2)
        SagaExecution.objects.create(
            saga_type="purchase.receive", aggregate_type="purchase_order", aggregate_id="9",
            company_id=1, idempotency_key="p1", status=SagaExecution.Status.FAILED, attempts=4,
        )

    def test_drafts_to_review_older_first_with_severity(self):
        alerts = client_for(1).get("/api/purchases/alerts/").data["alerts"]
        self.assertEqual([(a["data"]["invoice_number"], a["severity"]) for a in alerts], [("OLD-1", "MEDIUM"), ("NEW-1", "LOW")])
        self.assertEqual(alerts[0]["data"]["age_days"], 10)
        self.assertEqual(alerts[0]["type"], "SUPPLIER_INVOICE_TO_REVIEW")

    def test_failed_saga_needs_manage_purchases(self):
        alerts = client_for(1, ("VIEW_PURCHASES", "MANAGE_PURCHASES")).get("/api/purchases/alerts/").data["alerts"]
        self.assertEqual(alerts[0]["type"], "FAILED_SAGA")
        self.assertEqual(alerts[0]["link"], "/purchases")

    def test_permissions(self):
        self.assertEqual(client_for(1, ()).get("/api/purchases/alerts/").status_code, 403)

    @override_settings(SERVICE_SHARED_SECRET="digest-secret", AUTH_SERVICE_SHARED_SECRET="digest-secret")
    def test_internal_route(self):
        url = "/api/purchases/internal/alerts/"
        self.assertEqual(APIClient().get(url, {"company_id": 1}, HTTP_X_SERVICE_TOKEN="nope").status_code, 403)
        data = APIClient().get(url, {"company_id": 1}, HTTP_X_SERVICE_TOKEN="digest-secret").data
        self.assertEqual(data["count"], 3)
