from datetime import timedelta
from decimal import Decimal

from django.db.models import Count, Sum, F, Q
from django.db.models.functions import TruncDate, TruncMonth
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import RolePermissionRequiredMixin
from catalog.models import Product
from inventory.models import StockBalance, Warehouse
from purchases.models import PurchaseOrder, GoodsReceipt, SupplierReturn
from sales.models import SalesInvoice, SalesInvoiceItem, InvoicePayment, SalesOrder
from .permissions import HasAllReportPermissions


def _date_range(params, default_days=30):
    today = timezone.localdate()
    raw_start, raw_end = params.get("date_from"), params.get("date_to")
    start = parse_date(raw_start) if raw_start else today - timedelta(days=default_days - 1)
    end = parse_date(raw_end) if raw_end else today
    if (raw_start and start is None) or (raw_end and end is None):
        raise ValidationError({"date": "Use YYYY-MM-DD for date_from and date_to."})
    if start > end:
        raise ValidationError({"date_to": "Must be on or after date_from."})
    return start, end


def _sales_metrics(company_id, start, end):
    invoices = SalesInvoice.objects.using("sales").filter(
        company_id=company_id, issue_date__gte=start, issue_date__lte=end
    ).exclude(status=SalesInvoice.Status.VOID)
    totals = invoices.aggregate(
        invoice_count=Count("id"),
        invoiced=Sum("total"),
        collected=Sum("amount_paid"),
        subtotal=Sum("subtotal"),
        discounts=Sum("discount"),
        tax=Sum("tax_total"),
    )
    for key in ("invoiced", "collected", "subtotal", "discounts", "tax"):
        totals[key] = totals[key] or Decimal("0.00")
    totals["outstanding"] = totals["invoiced"] - totals["collected"]
    totals["currency"] = "MAD"
    return totals


def _inventory_metrics(company_id):
    balances = StockBalance.objects.using("inventory").filter(
        company_id=company_id, warehouse__company_id=company_id,
        warehouse__is_active=True,
    )
    aggregate = balances.aggregate(
        total_units=Sum("quantity"),
        low_stock_lines=Count("id", filter=Q(minimum_stock__gt=0, quantity__lte=F("minimum_stock"))),
        tracked_products=Count("product_id", distinct=True),
    )
    # Aggregate warehouse quantities in the Inventory database first. Only
    # one row per product then crosses into Python for the Catalogue price
    # lookup, avoiding materializing every warehouse/product balance row.
    quantities_by_product = list(
        balances.values("product_id").annotate(total_quantity=Sum("quantity"))
    )
    product_ids = [row["product_id"] for row in quantities_by_product]
    prices = dict(Product.objects.using("catalog").filter(
        company_id=company_id, pk__in=product_ids
    ).values_list("id", "purchase_price"))
    stock_value = sum(
        (row["total_quantity"] * prices.get(row["product_id"], Decimal("0.00"))
         for row in quantities_by_product),
        Decimal("0.00"),
    )
    active_warehouses = Warehouse.objects.using("inventory").filter(
        company_id=company_id, is_active=True
    ).count()
    return {
        "total_units": aggregate["total_units"] or Decimal("0.000"),
        "tracked_products": aggregate["tracked_products"] or 0,
        "low_stock_lines": aggregate["low_stock_lines"] or 0,
        "active_warehouses": active_warehouses,
        "estimated_purchase_cost_value": stock_value.quantize(Decimal("0.01")),
        "currency": "MAD",
    }


def _purchase_metrics(company_id, start, end):
    orders = PurchaseOrder.objects.using("purchases").filter(
        company_id=company_id, order_date__gte=start, order_date__lte=end
    ).exclude(status=PurchaseOrder.Status.CANCELLED)
    totals = orders.aggregate(order_count=Count("id"))
    ordered_totals_by_currency = {
        row["currency"]: row["ordered_total"] or Decimal("0.00")
        for row in orders.values("currency").annotate(ordered_total=Sum("total")).order_by("currency")
    }
    receipts = GoodsReceipt.objects.using("purchases").filter(
        company_id=company_id, received_at__date__gte=start, received_at__date__lte=end
    ).count()
    returns = SupplierReturn.objects.using("purchases").filter(
        company_id=company_id, created_at__date__gte=start, created_at__date__lte=end
    ).count()
    return {
        "order_count": totals["order_count"] or 0,
        "ordered_totals_by_currency": ordered_totals_by_currency,
        "goods_receipt_count": receipts,
        "supplier_return_count": returns,
    }


class SalesOverviewReportAPIView(RolePermissionRequiredMixin, APIView):
    permission_map = {"read": "VIEW_INVOICES"}

    def get(self, request):
        start, end = _date_range(request.query_params)
        data = _sales_metrics(request.user.company_id, start, end)
        data.update({"date_from": start, "date_to": end})
        return Response(data)


class SalesTrendReportAPIView(RolePermissionRequiredMixin, APIView):
    permission_map = {"read": "VIEW_INVOICES"}

    def get(self, request):
        start, end = _date_range(request.query_params)
        period = request.query_params.get("period", "day")
        if period not in {"day", "month"}:
            raise ValidationError({"period": "Choose day or month."})
        invoices = SalesInvoice.objects.using("sales").filter(
            company_id=request.user.company_id,
            issue_date__gte=start, issue_date__lte=end,
        ).exclude(status=SalesInvoice.Status.VOID)
        truncator = TruncDate("issue_date") if period == "day" else TruncMonth("issue_date")
        rows = invoices.annotate(bucket=truncator).values("bucket").annotate(
            invoice_count=Count("id"), invoiced=Sum("total"), collected=Sum("amount_paid")
        ).order_by("bucket")
        return Response({
            "period": period, "date_from": start, "date_to": end,
            "results": [
                {"period": row["bucket"], "invoice_count": row["invoice_count"],
                 "invoiced": row["invoiced"] or Decimal("0.00"),
                 "collected": row["collected"] or Decimal("0.00")}
                for row in rows
            ],
        })


class TopSellingProductsReportAPIView(RolePermissionRequiredMixin, APIView):
    permission_map = {"read": "VIEW_INVOICES"}

    def get(self, request):
        start, end = _date_range(request.query_params)
        try:
            limit = int(request.query_params.get("limit", 10))
        except (TypeError, ValueError):
            raise ValidationError({"limit": "A valid integer is required."})
        if not 1 <= limit <= 50:
            raise ValidationError({"limit": "Must be between 1 and 50."})
        rows = SalesInvoiceItem.objects.using("sales").filter(
            invoice__company_id=request.user.company_id,
            invoice__issue_date__gte=start, invoice__issue_date__lte=end,
        ).exclude(invoice__status=SalesInvoice.Status.VOID).values(
            "product_id", "product_name", "sku"
        ).annotate(
            quantity_sold=Sum("quantity"), sales_total=Sum("subtotal")
        ).order_by("-quantity_sold", "-sales_total")[:limit]
        return Response({"date_from": start, "date_to": end, "results": list(rows)})


class InventorySummaryReportAPIView(RolePermissionRequiredMixin, APIView):
    permission_map = {"read": "VIEW_STOCK"}

    def get(self, request):
        return Response(_inventory_metrics(request.user.company_id))


class PurchasesSummaryReportAPIView(RolePermissionRequiredMixin, APIView):
    permission_map = {"read": "VIEW_PURCHASES"}

    def get(self, request):
        start, end = _date_range(request.query_params)
        data = _purchase_metrics(request.user.company_id, start, end)
        data.update({"date_from": start, "date_to": end})
        return Response(data)


class DashboardReportAPIView(APIView):
    permission_classes = [HasAllReportPermissions]

    def get(self, request):
        start, end = _date_range(request.query_params)
        company_id = request.user.company_id
        return Response({
            "date_from": start,
            "date_to": end,
            "sales": _sales_metrics(company_id, start, end),
            "inventory": _inventory_metrics(company_id),
            "purchases": _purchase_metrics(company_id, start, end),
        })
