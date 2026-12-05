from datetime import date
from decimal import Decimal
from types import SimpleNamespace

from django.test import SimpleTestCase

from .documents import render_invoice_pdf


class InvoicePDFRenderingTests(SimpleTestCase):
    def make_invoice(self):
        item = SimpleNamespace(
            product_name="Clavier mécanique",
            sku="TEST-KB-001",
            quantity=Decimal("2.000"),
            unit_price=Decimal("150.00"),
            subtotal=Decimal("300.00"),
        )
        return SimpleNamespace(
            invoice_number="INV-2026-000001",
            status="ISSUED",
            issue_date=date(2026, 12, 3),
            due_date=date(2026, 12, 17),
            currency="MAD",
            customer_name="Client Démo",
            customer_email="client@example.ma",
            customer_id=12,
            subtotal=Decimal("300.00"),
            discount=Decimal("10.00"),
            tax_total=Decimal("0.00"),
            total=Decimal("290.00"),
            amount_paid=Decimal("100.00"),
            notes="Merci pour votre commande.",
            items=SimpleNamespace(all=lambda: [item]),
        )

    def test_rendered_invoice_is_a_downloadable_pdf(self):
        company = SimpleNamespace(
            name="Société Démo SARL",
            address="12, avenue Mohammed V, Settat",
            phone="+212 5 00 00 00 00",
            email="contact@example.ma",
            ice="001234567000089",
        )

        response = render_invoice_pdf(self.make_invoice(), company=company)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertEqual(
            response["Content-Disposition"],
            'attachment; filename="INV-2026-000001.pdf"',
        )
        self.assertEqual(response["Cache-Control"], "private, no-store")
        self.assertTrue(response.content.startswith(b"%PDF-"))

    def test_invoice_pdf_renders_without_registered_company_profile(self):
        response = render_invoice_pdf(self.make_invoice(), company=None)

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.content.startswith(b"%PDF-"))

    def test_invoice_number_is_sanitized_before_being_used_in_download_header(self):
        invoice = self.make_invoice()
        invoice.invoice_number = 'INV/"\r\nX-Injected: yes'
        response = render_invoice_pdf(invoice)

        self.assertEqual(
            response["Content-Disposition"],
            'attachment; filename="INV-X-Injected-yes.pdf"',
        )
        self.assertNotIn("\r", response["Content-Disposition"])
        self.assertNotIn("\n", response["Content-Disposition"])
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")
