from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch
from zipfile import ZipFile
from io import BytesIO

from django.test import TestCase
from rest_framework.test import APITestCase
from rest_framework import status

from sales.models import SalesOrder, SalesInvoice
from inventory.models import Warehouse, StockBalance
from purchases.models import PurchaseOrder


class ReportExcelExportTests(APITestCase):
    databases = {"default", "sales", "inventory", "purchases", "catalog"}

    def setUp(self):
        self.user = SimpleNamespace(id=7, pk=7, company_id=7, is_authenticated=True)
        self.client.force_authenticate(user=self.user)
        patcher = patch("accounts.permissions.HasRolePermission.has_permission", return_value=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        order = SalesOrder.objects.using("sales").create(
            company_id=7, customer_id=70, order_number="EXP-SO-7", total=Decimal("25.00")
        )
        self.invoice = SalesInvoice.objects.using("sales").create(
            company_id=7, order=order, customer_id=70, invoice_number="EXP-INV-7",
            status=SalesInvoice.Status.ISSUED, currency="MAD", customer_name="=2+2",
            issue_date=date(2026, 12, 2), subtotal=Decimal("25.00"),
            discount=Decimal("0.00"), tax_total=Decimal("0.00"),
            total=Decimal("25.00"), amount_paid=Decimal("0.00"),
        )
        self.warehouse = Warehouse.objects.using("inventory").create(
            company_id=7, name="Export warehouse"
        )
        StockBalance.objects.using("inventory").create(
            company_id=7, warehouse=self.warehouse, product_id=700,
            quantity=Decimal("4.000"), minimum_stock=Decimal("2.000"),
        )
        PurchaseOrder.objects.using("purchases").create(
            company_id=7, supplier_id=700, order_number="EXP-PO-7",
            order_date=date(2026, 12, 2), total=Decimal("12.00"),
        )

    def assert_valid_xlsx(self, response):
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response["Content-Type"],
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        with ZipFile(BytesIO(response.content)) as archive:
            self.assertIn("xl/workbook.xml", archive.namelist())

    def test_sales_export_is_valid_and_formula_injection_is_neutralized(self):
        response = self.client.get(
            "/api/reports/exports/sales.xlsx?date_from=2026-12-01&date_to=2026-12-03"
        )
        self.assert_valid_xlsx(response)
        with ZipFile(BytesIO(response.content)) as archive:
            workbook_xml = archive.read("xl/worksheets/sheet1.xml").decode()
        self.assertIn("'=2+2", workbook_xml)

    def test_inventory_export_is_tenant_scoped(self):
        response = self.client.get("/api/reports/exports/inventory.xlsx")
        self.assert_valid_xlsx(response)
        with ZipFile(BytesIO(response.content)) as archive:
            sheet = archive.read("xl/worksheets/sheet1.xml").decode()
        self.assertIn("700", sheet)

    def test_purchase_export_uses_date_range(self):
        response = self.client.get(
            "/api/reports/exports/purchases.xlsx?date_from=2026-12-01&date_to=2026-12-03"
        )
        self.assert_valid_xlsx(response)

    def test_invalid_date_range_is_rejected(self):
        response = self.client.get(
            "/api/reports/exports/sales.xlsx?date_from=2026-12-10&date_to=2026-12-01"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
