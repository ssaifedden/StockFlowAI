from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

from rest_framework.test import APITestCase
from rest_framework import status

from .models import SalesOrder, SalesInvoice, SalesInvoiceItem


class SalesInvoicePDFTests(APITestCase):
    databases = {"default", "sales"}

    def setUp(self):
        self.user = SimpleNamespace(id=5, pk=5, company_id=5, is_authenticated=True)
        self.client.force_authenticate(user=self.user)
        patcher = patch("accounts.permissions.HasRolePermission.has_permission", return_value=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        order = SalesOrder.objects.using("sales").create(
            company_id=5, customer_id=50, order_number="PDF-SO-5", total=Decimal("30.00")
        )
        self.invoice = SalesInvoice.objects.using("sales").create(
            company_id=5, order=order, customer_id=50, invoice_number="PDF-INV-5",
            status=SalesInvoice.Status.ISSUED, currency="MAD", customer_name="Test Customer",
            issue_date=date(2026, 12, 2), subtotal=Decimal("30.00"),
            discount=Decimal("0.00"), tax_total=Decimal("0.00"),
            total=Decimal("30.00"), amount_paid=Decimal("10.00"),
        )
        SalesInvoiceItem.objects.using("sales").create(
            invoice=self.invoice, product_id=500, product_name="Snapshot product",
            sku="SNAP-500", quantity=Decimal("2.000"),
            unit_price=Decimal("15.00"), subtotal=Decimal("30.00"),
        )

    def test_invoice_pdf_returns_pdf_from_immutable_snapshot(self):
        response = self.client.get(f"/api/sales/invoices/{self.invoice.pk}/pdf/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertTrue(response.content.startswith(b"%PDF"))
        self.assertIn("PDF-INV-5", response["Content-Disposition"])

    def test_invoice_pdf_does_not_disclose_another_company_invoice(self):
        other_order = SalesOrder.objects.using("sales").create(
            company_id=6, customer_id=60, order_number="PDF-SO-6", total=Decimal("1.00")
        )
        other_invoice = SalesInvoice.objects.using("sales").create(
            company_id=6, order=other_order, customer_id=60, invoice_number="PDF-INV-6",
            status=SalesInvoice.Status.ISSUED, currency="MAD", customer_name="Other",
            issue_date=date(2026, 12, 2), subtotal=Decimal("1.00"),
            discount=Decimal("0.00"), tax_total=Decimal("0.00"),
            total=Decimal("1.00"), amount_paid=Decimal("0.00"),
        )
        response = self.client.get(f"/api/sales/invoices/{other_invoice.pk}/pdf/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_void_invoice_cannot_be_exported(self):
        self.invoice.status = SalesInvoice.Status.VOID
        self.invoice.save(using="sales", update_fields=["status"])
        response = self.client.get(f"/api/sales/invoices/{self.invoice.pk}/pdf/")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
