from datetime import date
from decimal import Decimal
from io import BytesIO

from openpyxl import load_workbook
from types import SimpleNamespace
from unittest.mock import patch

from django.test import TestCase
from rest_framework.test import APITestCase
from rest_framework import status

from sales.models import SalesOrder, SalesInvoice, SalesInvoiceItem
from inventory.models import Warehouse, StockBalance
from purchases.models import PurchaseOrder
from catalog.models import Category, Product


class ReportsAPITests(APITestCase):
    databases = {"default", "sales", "inventory", "purchases", "catalog"}

    def setUp(self):
        self.user = SimpleNamespace(id=1, pk=1, company_id=1, is_authenticated=True)
        self.client.force_authenticate(user=self.user)
        patcher = patch("accounts.permissions.HasRolePermission.has_permission", return_value=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.warehouse = Warehouse.objects.using("inventory").create(
            company_id=1, name="Main", is_default=True
        )
        self.foreign_warehouse = Warehouse.objects.using("inventory").create(
            company_id=2, name="Foreign"
        )
        self.order = SalesOrder.objects.using("sales").create(
            company_id=1, customer_id=11, order_number="RPT-SO-1", total=Decimal("100.00")
        )
        self.invoice = SalesInvoice.objects.using("sales").create(
            company_id=1, order=self.order, customer_id=11, invoice_number="RPT-INV-1",
            status=SalesInvoice.Status.PARTIALLY_PAID, currency="MAD",
            customer_name="Test", issue_date=date(2026, 12, 2),
            subtotal=Decimal("100.00"), discount=Decimal("0.00"),
            tax_total=Decimal("0.00"), total=Decimal("100.00"),
            amount_paid=Decimal("40.00"),
        )
        self.foreign_order = SalesOrder.objects.using("sales").create(
            company_id=2, customer_id=22, order_number="RPT-SO-2", total=Decimal("900.00")
        )
        SalesInvoice.objects.using("sales").create(
            company_id=2, order=self.foreign_order, customer_id=22, invoice_number="RPT-INV-2",
            status=SalesInvoice.Status.PAID, currency="MAD", customer_name="Other",
            issue_date=date(2026, 12, 2), subtotal=Decimal("900.00"),
            discount=Decimal("0.00"), tax_total=Decimal("0.00"),
            total=Decimal("900.00"), amount_paid=Decimal("900.00"),
        )
        StockBalance.objects.using("inventory").create(
            company_id=1, warehouse=self.warehouse, product_id=1001,
            quantity=Decimal("5.000"), minimum_stock=Decimal("5.000"),
        )
        StockBalance.objects.using("inventory").create(
            company_id=2, warehouse=self.foreign_warehouse, product_id=2001,
            quantity=Decimal("80.000"), minimum_stock=Decimal("2.000"),
        )
        PurchaseOrder.objects.using("purchases").create(
            company_id=1, supplier_id=50, order_number="RPT-PO-1",
            order_date=date(2026, 12, 2), total=Decimal("75.00"),
        )
        PurchaseOrder.objects.using("purchases").create(
            company_id=1, supplier_id=50, order_number="RPT-PO-EUR",
            order_date=date(2026, 12, 2), currency="EUR", total=Decimal("20.00"),
        )
        PurchaseOrder.objects.using("purchases").create(
            company_id=2, supplier_id=60, order_number="RPT-PO-2",
            order_date=date(2026, 12, 2), total=Decimal("900.00"),
        )

    def test_sales_overview_is_tenant_scoped_and_separates_invoiced_from_collected(self):
        response = self.client.get("/api/reports/sales/overview/?date_from=2026-12-01&date_to=2026-12-03")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["invoice_count"], 1)
        self.assertEqual(response.data["invoiced"], Decimal("100.00"))
        self.assertEqual(response.data["collected"], Decimal("40.00"))
        self.assertEqual(response.data["outstanding"], Decimal("60.00"))

    def test_inventory_summary_excludes_foreign_company_stock(self):
        response = self.client.get("/api/reports/inventory/summary/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["total_units"], Decimal("5.000"))
        self.assertEqual(response.data["low_stock_lines"], 1)
        self.assertEqual(response.data["active_warehouses"], 1)

    def test_inventory_value_aggregates_product_quantities_across_warehouses(self):
        category = Category.objects.using("catalog").create(
            company_id=1, name="Report category"
        )
        product = Product.objects.using("catalog").create(
            company_id=1, category=category, name="Valued product",
            sku="REPORT-VALUE-1", purchase_price=Decimal("4.25"),
            selling_price=Decimal("8.00"),
        )
        second_warehouse = Warehouse.objects.using("inventory").create(
            company_id=1, name="Secondary"
        )
        StockBalance.objects.using("inventory").create(
            company_id=1, warehouse=self.warehouse, product_id=product.pk,
            quantity=Decimal("2.000"),
        )
        StockBalance.objects.using("inventory").create(
            company_id=1, warehouse=second_warehouse, product_id=product.pk,
            quantity=Decimal("3.000"),
        )

        response = self.client.get("/api/reports/inventory/summary/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response.data["estimated_purchase_cost_value"],
            Decimal("21.25"),
        )

    def test_purchase_summary_is_tenant_scoped_and_groups_totals_by_currency(self):
        response = self.client.get("/api/reports/purchases/summary/?date_from=2026-12-01&date_to=2026-12-03")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["order_count"], 2)
        self.assertEqual(
            response.data["ordered_totals_by_currency"],
            {"EUR": Decimal("20.00"), "MAD": Decimal("75.00")},
        )
        self.assertNotIn("ordered_total", response.data)
        self.assertNotIn("currency", response.data)

    def test_sales_trend_rejects_invalid_period(self):
        response = self.client.get("/api/reports/sales/trends/?period=year")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("period", response.data)

    def test_top_products_aggregates_invoice_snapshots_for_current_company(self):
        SalesInvoiceItem.objects.using("sales").create(
            invoice=self.invoice, product_id=1001, product_name="Widget",
            sku="W-1001", quantity=Decimal("3.000"),
            unit_price=Decimal("20.00"), subtotal=Decimal("60.00"),
        )
        response = self.client.get(
            "/api/reports/sales/top-products/?date_from=2026-12-01&date_to=2026-12-03"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 1)
        self.assertEqual(response.data["results"][0]["product_name"], "Widget")
        self.assertEqual(response.data["results"][0]["quantity_sold"], Decimal("3.000"))

    def test_dashboard_accepts_the_catalogued_view_reports_permission(self):
        with patch("reports.permissions.RolePermission.objects.filter") as permission_query:
            permission_query.return_value.values_list.return_value = ["VIEW_REPORTS"]
            response = self.client.get(
                "/api/reports/dashboard/?date_from=2026-12-01&date_to=2026-12-03"
            )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("sales", response.data)
        self.assertIn("inventory", response.data)
        self.assertIn("purchases", response.data)

    def test_dashboard_rejects_users_without_view_reports_permission(self):
        with patch("reports.permissions.RolePermission.objects.filter") as permission_query:
            permission_query.return_value.values_list.return_value = []
            response = self.client.get(
                "/api/reports/dashboard/?date_from=2026-12-01&date_to=2026-12-03"
            )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_top_products_limit_is_bounded(self):
        response = self.client.get("/api/reports/sales/top-products/?limit=500")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("limit", response.data)

    def test_date_range_rejects_reversed_dates(self):
        response = self.client.get("/api/reports/sales/overview/?date_from=2026-12-10&date_to=2026-12-01")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("date_to", response.data)


    def test_sales_excel_export_excludes_foreign_company_invoices(self):
        response = self.client.get(
            "/api/reports/exports/sales.xlsx?date_from=2026-12-01&date_to=2026-12-03"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        workbook = load_workbook(BytesIO(response.content), read_only=True)
        rows = list(workbook.active.values)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[1][0], "RPT-INV-1")
        self.assertNotIn("RPT-INV-2", [row[0] for row in rows[1:]])

    def test_inventory_excel_export_excludes_foreign_company_stock(self):
        response = self.client.get("/api/reports/exports/inventory.xlsx")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        workbook = load_workbook(BytesIO(response.content), read_only=True)
        rows = list(workbook.active.values)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[1][0], "Main")
        self.assertEqual(rows[1][1], 1001)
        self.assertNotIn(2001, [row[1] for row in rows[1:]])

    def test_purchases_excel_export_excludes_foreign_company_orders(self):
        response = self.client.get(
            "/api/reports/exports/purchases.xlsx?date_from=2026-12-01&date_to=2026-12-03"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        workbook = load_workbook(BytesIO(response.content), read_only=True)
        rows = list(workbook.active.values)
        self.assertEqual(len(rows), 3)
        exported_order_numbers = [row[0] for row in rows[1:]]
        self.assertIn("RPT-PO-1", exported_order_numbers)
        self.assertIn("RPT-PO-EUR", exported_order_numbers)
        self.assertNotIn("RPT-PO-2", exported_order_numbers)
