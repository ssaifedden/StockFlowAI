"""Tenant-scoped Excel exports built only from Reporting's event projections.

These are event-ledger exports, not live operational database snapshots. In
particular, the inventory export is a movement ledger and must not be presented
as current on-hand stock or inventory valuation.
"""
from decimal import Decimal

from django.http import HttpResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiResponse, extend_schema
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from rest_framework.exceptions import ValidationError

from .models import EventFact
from .views import DATE_RANGE_PARAMETERS, ProtectedReport, date_range


MAX_EXPORT_ROWS = 5000
XLSX_CONTENT_TYPE = (
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
)


def _safe_cell(value):
    """Neutralize untrusted text that Excel could interpret as a formula."""
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + value
    return value


def _workbook_response(title, headers, rows, filename):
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
    for cells in sheet.columns:
        width = min(max(len(str(cell.value or "")) for cell in cells) + 2, 40)
        sheet.column_dimensions[get_column_letter(cells[0].column)].width = max(12, width)

    response = HttpResponse(content_type=XLSX_CONTENT_TYPE)
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    workbook.save(response)
    return response


def _export_schema(summary):
    return extend_schema(
        summary=summary,
        parameters=DATE_RANGE_PARAMETERS,
        responses={
            (200, XLSX_CONTENT_TYPE): OpenApiTypes.BINARY,
            400: OpenApiResponse(
                OpenApiTypes.OBJECT,
                description=f"Invalid date range, or more than {MAX_EXPORT_ROWS} rows to export.",
            ),
        },
    )


class ReportExportBaseView(ProtectedReport):
    def _facts(self, request, event_types):
        start, end = date_range(request.query_params)
        queryset = EventFact.objects.filter(
            company_id=request.user.company_id,
            event_type__in=event_types,
            occurred_at__date__gte=start,
            occurred_at__date__lte=end,
        ).order_by("occurred_at", "id")
        rows = list(queryset[: MAX_EXPORT_ROWS + 1])
        if len(rows) > MAX_EXPORT_ROWS:
            raise ValidationError({
                "export": f"Too many events. Narrow the date range to {MAX_EXPORT_ROWS} rows or fewer."
            })
        return start, end, rows


class SalesExcelExportView(ReportExportBaseView):
    required_permission = "VIEW_INVOICES"

    @_export_schema("Export issued sales invoices to Excel")
    def get(self, request):
        _start, _end, events = self._facts(
            request, ["sales.invoice.issued", "sales.invoice.voided",
                      "sales.invoice.payment_recorded"]
        )
        issued_events = [event for event in events if event.event_type == "sales.invoice.issued"]
        invoice_ids = [event.payload.get("invoice_id") for event in issued_events
                       if event.payload.get("invoice_id") is not None]
        voided = set(EventFact.objects.filter(
            company_id=request.user.company_id,
            event_type="sales.invoice.voided",
            payload__invoice_id__in=invoice_ids,
        ).values_list("payload__invoice_id", flat=True))
        payments = {}
        for payload in EventFact.objects.filter(
            company_id=request.user.company_id,
            event_type="sales.invoice.payment_recorded",
            payload__invoice_id__in=invoice_ids,
        ).values_list("payload", flat=True):
            invoice_id = payload.get("invoice_id")
            payments[invoice_id] = payments.get(invoice_id, Decimal("0")) + Decimal(
                str(payload.get("amount", "0"))
            )
        rows = []
        for event in issued_events:
            payload = event.payload
            if payload.get("invoice_id") in voided:
                continue
            paid = payments.get(payload.get("invoice_id"), Decimal("0"))
            total = Decimal(str(payload.get("total", "0")))
            rows.append((
                payload.get("invoice_number", ""),
                payload.get("invoice_id", ""),
                payload.get("issue_date", event.occurred_at.date()),
                payload.get("currency", ""),
                payload.get("subtotal", "0"),
                payload.get("discount", "0"),
                payload.get("tax_total", "0"),
                total,
                paid,
                total - paid,
            ))
        return _workbook_response(
            "Sales", ["Invoice", "Invoice ID", "Issue date", "Currency",
                      "Subtotal", "Discount", "Tax", "Total", "Paid", "Outstanding"],
            rows, "stockflow-sales-report.xlsx",
        )


class PurchasesExcelExportView(ReportExportBaseView):
    required_permission = "VIEW_PURCHASES"

    @_export_schema("Export submitted purchase orders to Excel")
    def get(self, request):
        _start, _end, events = self._facts(
            request, ["purchases.order.submitted", "purchases.order.cancelled"]
        )
        submitted_events = [event for event in events if event.event_type == "purchases.order.submitted"]
        order_ids = [event.payload.get("order_id") for event in submitted_events
                     if event.payload.get("order_id") is not None]
        cancelled = set(EventFact.objects.filter(
            company_id=request.user.company_id,
            event_type="purchases.order.cancelled",
            payload__order_id__in=order_ids,
        ).values_list("payload__order_id", flat=True))
        rows = []
        for event in submitted_events:
            payload = event.payload
            if payload.get("order_id") in cancelled:
                continue
            rows.append((
                payload.get("order_number", ""),
                payload.get("order_id", ""),
                payload.get("supplier_id", ""),
                payload.get("status", ""),
                payload.get("order_date", event.occurred_at.date()),
                payload.get("currency", ""),
                payload.get("subtotal", "0"),
                payload.get("discount", "0"),
                payload.get("total", "0"),
            ))
        return _workbook_response(
            "Purchases", ["Purchase order", "Order ID", "Supplier ID", "Status",
                          "Order date", "Currency", "Subtotal", "Discount", "Total"],
            rows, "stockflow-purchases-report.xlsx",
        )


class InventoryExcelExportView(ReportExportBaseView):
    required_permission = "VIEW_STOCK"

    @_export_schema("Export the stock movement ledger to Excel")
    def get(self, request):
        event_types = [
            "inventory.stock_in.completed",
            "inventory.stock_out.completed",
            "inventory.stock_adjustment.completed",
            "inventory.stock_transfer.completed",
            "inventory.stock_count.completed",
        ]
        _start, _end, events = self._facts(request, event_types)
        rows = []
        for event in events:
            payload = event.payload
            items = payload.get("items") or [payload]
            for item in items:
                rows.append((
                    event.occurred_at.isoformat(),
                    event.event_type,
                    payload.get("movement_id", payload.get("transfer_id", payload.get("count_id", ""))),
                    item.get("product_id", ""),
                    item.get("quantity", item.get("delta", "")),
                    item.get("system_quantity", ""),
                    item.get("counted_quantity", ""),
                    payload.get("warehouse_id", payload.get("source_warehouse_id", "")),
                    payload.get("destination_warehouse_id", ""),
                    payload.get("reference", ""),
                ))
                if len(rows) > MAX_EXPORT_ROWS:
                    raise ValidationError({
                        "export": f"Too many movement rows. Narrow the date range to {MAX_EXPORT_ROWS} rows or fewer."
                    })
        return _workbook_response(
            "Inventory movements",
            ["Occurred at", "Event", "Movement ID", "Product ID", "Quantity / Delta",
             "System quantity", "Counted quantity", "Source warehouse",
             "Destination warehouse", "Reference"],
            rows, "stockflow-inventory-movements.xlsx",
        )
