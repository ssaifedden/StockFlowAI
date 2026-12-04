from datetime import timedelta
from decimal import Decimal

from django.db.models import Sum
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import RolePermissionRequiredMixin
from catalog.models import Product
from inventory.models import StockBalance
from sales.models import SalesInvoice, SalesOrder, SalesOrderItem


def _bounded_days(request, name, default, minimum, maximum):
    raw = request.query_params.get(name, default)
    try:
        value = int(raw)
    except (TypeError, ValueError):
        raise ValidationError({name: "A valid integer is required."})
    if not minimum <= value <= maximum:
        raise ValidationError({name: f"Must be between {minimum} and {maximum}."})
    return value


class StockDemandForecastAPIView(RolePermissionRequiredMixin, APIView):
    """
    Transparent baseline forecast from confirmed sales-order history.

    This is a statistical moving-average baseline, not a trained ML model.
    It deliberately returns insufficient-data states instead of inventing
    demand for products with no qualifying sales history.
    """

    permission_map = {"read": "VIEW_STOCK"}

    def get(self, request):
        company_id = request.user.company_id
        lookback_days = _bounded_days(request, "lookback_days", 90, 7, 365)
        horizon_days = _bounded_days(request, "horizon_days", 30, 7, 90)
        today = timezone.localdate()
        start_date = today - timedelta(days=lookback_days - 1)

        products = list(
            Product.objects.using("catalog")
            .filter(company_id=company_id, is_active=True)
            .values("id", "name", "sku", "unit")
            .order_by("name")
        )
        if not products:
            return Response({
                "method": "calendar_day_moving_average",
                "lookback_days": lookback_days,
                "horizon_days": horizon_days,
                "generated_at": timezone.now(),
                "results": [],
            })

        product_ids = [item["id"] for item in products]
        stock_rows = StockBalance.objects.using("inventory").filter(
            company_id=company_id,
            warehouse__company_id=company_id,
            warehouse__is_active=True,
            product_id__in=product_ids,
        ).values("product_id").annotate(on_hand=Sum("quantity"))
        stock_by_product = {
            row["product_id"]: row["on_hand"] or Decimal("0")
            for row in stock_rows
        }

        demand_rows = (
            SalesOrderItem.objects.using("sales")
            .filter(
                order__company_id=company_id,
                order__status=SalesOrder.Status.CONFIRMED,
                order__created_at__date__gte=start_date,
                order__created_at__date__lte=today,
                product_id__in=product_ids,
            )
            .values("product_id")
            .annotate(units_sold=Sum("quantity"))
        )
        demand_by_product = {
            row["product_id"]: row["units_sold"] or Decimal("0")
            for row in demand_rows
        }

        results = []
        for product in products:
            product_id = product["id"]
            units_sold = demand_by_product.get(product_id, Decimal("0"))
            average_daily_demand = units_sold / Decimal(lookback_days)
            on_hand = stock_by_product.get(product_id, Decimal("0"))
            has_history = units_sold > 0
            days_of_cover = (
                (on_hand / average_daily_demand).quantize(Decimal("0.1"))
                if has_history else None
            )
            projected_demand = (average_daily_demand * horizon_days).quantize(
                Decimal("0.001")
            )
            results.append({
                "product_id": product_id,
                "product_name": product["name"],
                "sku": product["sku"],
                "unit": product["unit"],
                "on_hand": on_hand,
                "units_sold_in_lookback": units_sold,
                "average_daily_demand": average_daily_demand.quantize(Decimal("0.001")),
                "projected_demand": projected_demand,
                "days_of_cover": days_of_cover,
                "stockout_within_horizon": (
                    bool(days_of_cover is not None and days_of_cover <= horizon_days)
                ),
                "data_status": "AVAILABLE" if has_history else "INSUFFICIENT_HISTORY",
            })

        results.sort(
            key=lambda row: (
                row["days_of_cover"] is None,
                row["days_of_cover"] if row["days_of_cover"] is not None else Decimal("Infinity"),
                row["product_name"].lower(),
            )
        )
        return Response({
            "method": "calendar_day_moving_average",
            "lookback_days": lookback_days,
            "horizon_days": horizon_days,
            "date_from": start_date,
            "date_to": today,
            "generated_at": timezone.now(),
            "limitations": [
                "Uses confirmed sales orders only and a flat calendar-day average.",
                "Does not model seasonality, supplier lead times, safety stock, or future promotions.",
                "Treat results as decision support, not an automatic replenishment command.",
            ],
            "results": results,
        })


class SalesRevenueForecastAPIView(RolePermissionRequiredMixin, APIView):
    """
    Revenue baseline using the trailing calendar-day average of issued invoices.
    No forecast is produced when there is no non-void issued invoice history.
    """

    permission_map = {"read": "VIEW_INVOICES"}

    def get(self, request):
        company_id = request.user.company_id
        lookback_days = _bounded_days(request, "lookback_days", 90, 7, 365)
        horizon_days = _bounded_days(request, "horizon_days", 30, 7, 90)
        today = timezone.localdate()
        start_date = today - timedelta(days=lookback_days - 1)

        daily_rows = list(
            SalesInvoice.objects.using("sales")
            .filter(
                company_id=company_id,
                issue_date__gte=start_date,
                issue_date__lte=today,
                status__in=[
                    SalesInvoice.Status.ISSUED,
                    SalesInvoice.Status.PARTIALLY_PAID,
                    SalesInvoice.Status.PAID,
                ],
            )
            .values("issue_date")
            .annotate(revenue=Sum("total"))
            .order_by("issue_date")
        )
        historical_revenue = sum(
            (row["revenue"] or Decimal("0.00") for row in daily_rows),
            Decimal("0.00"),
        )
        has_history = bool(daily_rows)
        average_daily_revenue = (
            historical_revenue / Decimal(lookback_days)
            if has_history else None
        )
        projected_revenue = (
            (average_daily_revenue * horizon_days).quantize(Decimal("0.01"))
            if average_daily_revenue is not None else None
        )

        return Response({
            "method": "calendar_day_moving_average",
            "lookback_days": lookback_days,
            "horizon_days": horizon_days,
            "date_from": start_date,
            "date_to": today,
            "generated_at": timezone.now(),
            "data_status": "AVAILABLE" if has_history else "INSUFFICIENT_HISTORY",
            "historical_invoice_revenue": historical_revenue,
            "average_daily_revenue": (
                average_daily_revenue.quantize(Decimal("0.01"))
                if average_daily_revenue is not None else None
            ),
            "projected_revenue": projected_revenue,
            "daily_history": [
                {"date": row["issue_date"], "revenue": row["revenue"] or Decimal("0.00")}
                for row in daily_rows
            ],
            "limitations": [
                "Uses issued, partially paid, and paid invoices; void and draft invoices are excluded.",
                "Uses a flat calendar-day average and does not model seasonality or market changes.",
                "This baseline is not a trained machine-learning model and is not a revenue guarantee.",
            ],
        })
