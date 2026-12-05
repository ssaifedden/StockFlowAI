"""Tenant-scoped spreadsheet exports for reporting endpoints."""
from datetime import date
from decimal import Decimal

from django.http import HttpResponse
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from rest_framework.exceptions import ValidationError
from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated

from accounts.permissions import HasRolePermission
from catalog.models import Product
from inventory.models import StockBalance
from purchases.models import PurchaseOrder
from sales.models import SalesInvoice
from .views import _date_range


MAX_EXPORT_ROWS = 5000


def _safe_cell(value):
    """Prevent untrusted text from being interpreted as an Excel formula."""
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + value
    return value


def workbook_response(title, headers, rows, filename):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = title[:31]
    sheet.append(headers)
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F4E78")
    for row in rows:
        sheet.append([_safe_cell(value) for value in row])
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    for column_cells in sheet.columns:
        max_length = min(max(len(str(cell.value or "")) for cell in column_cells) + 2, 40)
        sheet.column_dimensions[get_column_letter(column_cells[0].column)].width = max(12, max_length)
    response = HttpResponse(
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    workbook.save(response)
    return response


class ReportExportBaseAPIView(APIView):
    permission_classes = [IsAuthenticated, HasRolePermission]
    required_permission = None

    def get_date_range(self, request):
        return _date_range(request.query_params)

    def ensure_limit(self, queryset):
        rows = list(queryset[:MAX_EXPORT_ROWS + 1])
        if len(rows) > MAX_EXPORT_ROWS:
            raise ValidationError({
                "export": f"Too many rows. Narrow the filters to {MAX_EXPORT_ROWS} rows or fewer."
            })
        return rows


class SalesReportExcelExportAPIView(ReportExportBaseAPIView):
    required_permission = "VIEW_INVOICES"

    def get(self, request):
        start, end = self.get_date_range(request)
        invoices = self.ensure_limit(
            SalesInvoice.objects.using("sales").filter(
                company_id=request.user.company_id,
                issue_date__gte=start, issue_date__lte=end,
            ).exclude(status=SalesInvoice.Status.VOID).order_by("issue_date", "id")
        )
        rows = [
            (
                invoice.invoice_number, invoice.customer_name, invoice.status,
                invoice.issue_date, invoice.due_date, invoice.currency,
                invoice.subtotal, invoice.discount, invoice.tax_total, invoice.total,
                invoice.amount_paid, invoice.total - invoice.amount_paid,
            )
            for invoice in invoices
        ]
        return workbook_response(
            "Sales", ["Invoice", "Customer", "Status", "Issue date", "Due date",
            "Currency", "Subtotal", "Discount", "Tax", "Total", "Paid", "Outstanding"],
            rows, "stockflow-sales-report.xlsx",
        )


class InventoryReportExcelExportAPIView(ReportExportBaseAPIView):
    required_permission = "VIEW_STOCK"

    def get(self, request):
        balances = self.ensure_limit(
            StockBalance.objects.using("inventory").filter(
                company_id=request.user.company_id,
                warehouse__company_id=request.user.company_id,
                warehouse__is_active=True,
            ).select_related("warehouse").order_by("warehouse__name", "product_id")
        )
        product_ids = {row.product_id for row in balances}
        products = {
            product.pk: product
            for product in Product.objects.using("catalog").filter(
                company_id=request.user.company_id, pk__in=product_ids
            )
        }
        rows = []
        for balance in balances:
            product = products.get(balance.product_id)
            rows.append((
                balance.warehouse.name, balance.product_id,
                product.name if product else "Unknown product",
                product.sku if product else "",
                balance.quantity, balance.minimum_stock,
                balance.quantity <= balance.minimum_stock if balance.minimum_stock > 0 else False,
                product.purchase_price if product else Decimal("0.00"),
            ))
        return workbook_response(
            "Inventory", ["Warehouse", "Product ID", "Product", "SKU", "On hand",
            "Minimum stock", "Low stock", "Purchase price"],
            rows, "stockflow-inventory-report.xlsx",
        )


class PurchasesReportExcelExportAPIView(ReportExportBaseAPIView):
    required_permission = "VIEW_PURCHASES"

    def get(self, request):
        start, end = self.get_date_range(request)
        orders = self.ensure_limit(
            PurchaseOrder.objects.using("purchases").filter(
                company_id=request.user.company_id,
                order_date__gte=start, order_date__lte=end,
            ).exclude(status=PurchaseOrder.Status.CANCELLED).order_by("order_date", "id")
        )
        rows = [
            (order.order_number, order.supplier_id, order.status, order.order_date,
             order.expected_delivery_date, order.currency, order.subtotal,
             order.discount, order.total)
            for order in orders
        ]
        return workbook_response(
            "Purchases", ["Purchase order", "Supplier ID", "Status", "Order date",
            "Expected delivery", "Currency", "Subtotal", "Discount", "Total"],
            rows, "stockflow-purchases-report.xlsx",
        )
