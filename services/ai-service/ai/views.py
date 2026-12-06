from collections import defaultdict
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.db.models import F, Sum
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny, BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema

from . import clients
from .forecasting import ML_MODEL, demand_sd, forecast
from .ml import company_models
from .models import DemandEvent, PurchaseLine, ReceiptSample
from .replenishment import plan, sort_key
from .serializers import DetailResponseSerializer, ForecastResponseSerializer, ReplenishmentResponseSerializer

MODEL_VERSION = "replenishment-1.1"  # 1.1: gradient-boosting model joins the backtest
SERVICE_LEVEL = 0.95
FORECAST_HORIZON = 28


class HealthView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"service": "ai-service", "status": "ok"})


class CanViewStock(BasePermission):
    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and "VIEW_STOCK" in user.permissions)


def _window():
    days = settings.AI_HISTORY_DAYS
    today = timezone.localdate()
    return today - timedelta(days=days - 1), days


def _demand_history(company_id, product_id=None):
    """Daily net customer demand per product over the history window (oldest day first)."""
    start, days = _window()
    rows = DemandEvent.objects.filter(company_id=company_id, occurred_at__date__gte=start)
    if product_id is not None:
        rows = rows.filter(product_id=product_id)
    series = defaultdict(lambda: [0.0] * days)
    for pid, occurred_at, quantity in rows.values_list("product_id", "occurred_at", "quantity"):
        index = (timezone.localtime(occurred_at).date() - start).days
        if 0 <= index < days:
            series[pid][index] += float(quantity)
    return start, days, series


def _ml_info(models):
    """What the gradient-boosting model was trained on, for the page and the report."""
    final = models.final if models.available else None
    return {
        "name": ML_MODEL,
        "available": final is not None,
        "trained_products": final.products if final else 0,
        "training_samples": final.samples if final else 0,
        "feature_importance": final.importance if final else {},
    }


def _lead_times(company_id):
    samples = defaultdict(list)
    for sample in ReceiptSample.objects.filter(company_id=company_id):
        samples[sample.supplier_id].append(sample.lead_days)
    return {supplier_id: (sum(values) / len(values), len(values)) for supplier_id, values in samples.items()}


def _r(value, digits=2):
    return None if value is None else round(float(value), digits)


class ReplenishmentView(APIView):
    """Forecast-based reorder proposals for every active product of the caller's company."""

    permission_classes = [CanViewStock]

    @extend_schema(
        summary="Reorder proposals with forecast, safety stock and risk per product",
        responses={
            200: ReplenishmentResponseSerializer,
            403: DetailResponseSerializer,
            503: OpenApiResponse(DetailResponseSerializer, description="Catalog or Inventory service unavailable."),
        },
    )
    def get(self, request):
        company_id = request.user.company_id
        token = request.auth["token"]
        start, days, series = _demand_history(company_id)
        ml_models = company_models(series, days)

        products = [p for p in clients.products(token) if p.get("is_active", True)]
        on_hand, minimum = defaultdict(float), defaultdict(float)
        for balance in clients.stock_balances(token):
            on_hand[balance["product_id"]] += float(balance["quantity"])
            minimum[balance["product_id"]] += float(balance.get("minimum_stock") or 0)
        suppliers = {s["id"]: s for s in clients.suppliers(token)}

        on_order = {
            row["product_id"]: float(row["open"])
            for row in PurchaseLine.objects.filter(company_id=company_id, status=PurchaseLine.Status.OPEN)
            .values("product_id")
            .annotate(open=Sum(F("quantity") - F("received_quantity")))
        }
        last_line = {}
        for line in (
            PurchaseLine.objects.filter(company_id=company_id)
            .exclude(status=PurchaseLine.Status.CANCELLED)
            .order_by("approved_at")
        ):
            last_line[line.product_id] = line
        lead_times = _lead_times(company_id)

        items = []
        for product in products:
            pid = product["id"]
            history = series.get(pid, [0.0] * days)
            fc = forecast(history, FORECAST_HORIZON, start.weekday(), ml=ml_models)
            daily = fc.mean_daily

            line = last_line.get(pid)
            supplier_id = line.supplier_id if line else None
            supplier = suppliers.get(supplier_id) if supplier_id else None
            if supplier_id in lead_times:
                lead, samples = lead_times[supplier_id]
                lead_source = "MEASURED"
            elif supplier and supplier.get("lead_time_days"):
                lead, samples, lead_source = float(supplier["lead_time_days"]), 0, "SUPPLIER"
            else:
                lead, samples, lead_source = float(settings.AI_DEFAULT_LEAD_TIME_DAYS), 0, "DEFAULT"
            lead = max(1.0, round(lead, 1))

            result = plan(
                on_hand=on_hand[pid],
                on_order=on_order.get(pid, 0.0),
                minimum_stock=minimum[pid],
                daily_demand=daily,
                daily_sd=demand_sd(history),
                lead_time_days=lead,
                review_days=settings.AI_REVIEW_DAYS,
                lead_time_assumed=lead_source == "DEFAULT",
            )
            unit_cost = float(line.unit_cost) if line and line.unit_cost else float(product.get("purchase_price") or 0)
            items.append(
                {
                    "product_id": pid,
                    "sku": product.get("sku", ""),
                    "product_name": product.get("name", ""),
                    "unit": product.get("unit", ""),
                    "on_hand": _r(on_hand[pid], 3),
                    "on_order": _r(on_order.get(pid, 0.0), 3),
                    "minimum_stock": _r(minimum[pid], 3),
                    "avg_daily_demand": _r(daily, 3),
                    "weekly_demand": _r(daily * 7),
                    "days_of_stock": _r(result.days_of_stock, 1),
                    "lead_time_days": lead,
                    "lead_time_source": lead_source,
                    "lead_time_samples": samples,
                    "safety_stock": _r(result.safety_stock),
                    "reorder_point": _r(result.reorder_point),
                    "suggested_quantity": result.suggested_quantity,
                    "risk": result.risk,
                    "supplier_id": supplier_id,
                    "supplier_name": supplier.get("name") if supplier else None,
                    "unit_cost": _r(unit_cost) if unit_cost else None,
                    "suggested_value": _r(unit_cost * result.suggested_quantity) if unit_cost else None,
                    "model": fc.model,
                    "wape": _r(fc.wape, 3),
                    "reasons": result.reasons,
                }
            )
        items.sort(key=sort_key)
        to_order = [item for item in items if item["suggested_quantity"] > 0]
        return Response(
            {
                "generated_at": timezone.now().isoformat(),
                "model_version": MODEL_VERSION,
                "service_level": SERVICE_LEVEL,
                "review_days": settings.AI_REVIEW_DAYS,
                "history_days": days,
                "ml_model": _ml_info(ml_models),
                "currency": "MAD",
                "summary": {
                    "products": len(items),
                    "high_risk": sum(1 for item in items if item["risk"] == "HIGH"),
                    "medium_risk": sum(1 for item in items if item["risk"] == "MEDIUM"),
                    "suggested_lines": len(to_order),
                    "suggested_value": _r(sum(item["suggested_value"] or 0 for item in to_order)),
                },
                "items": items,
            }
        )


class ForecastView(APIView):
    """Daily history, forecast with an 80 % band, and the holdout accuracy of every candidate model."""

    permission_classes = [CanViewStock]

    @extend_schema(
        summary="Demand history and forecast for one product",
        parameters=[
            OpenApiParameter(
                "horizon_days", int, default=FORECAST_HORIZON, description="Days to forecast, 7 to 90."
            ),
        ],
        responses={
            200: ForecastResponseSerializer,
            400: OpenApiResponse(OpenApiTypes.OBJECT, description="Invalid horizon_days."),
            403: DetailResponseSerializer,
            404: OpenApiResponse(DetailResponseSerializer, description="Product not found in the caller's company."),
            503: OpenApiResponse(DetailResponseSerializer, description="Catalog service unavailable."),
        },
    )
    def get(self, request, product_id):
        try:
            horizon = int(request.query_params.get("horizon_days", FORECAST_HORIZON))
        except ValueError:
            raise ValidationError({"horizon_days": "Must be an integer."})
        if not 7 <= horizon <= 90:
            raise ValidationError({"horizon_days": "Must be between 7 and 90."})

        clients.product(request.auth["token"], product_id)  # 404 if not in the caller's company
        # All products: the gradient-boosting model learns from the whole company.
        start, days, series = _demand_history(request.user.company_id)
        ml_models = company_models(series, days)
        history = series.get(product_id, [0.0] * days)
        fc = forecast(history, horizon, start.weekday(), ml=ml_models)
        first_day = start + timedelta(days=days)
        total = sum(history)
        return Response(
            {
                "product_id": product_id,
                "generated_at": timezone.now().isoformat(),
                "horizon_days": horizon,
                "model": fc.model,
                "history": [
                    {"date": (start + timedelta(days=i)).isoformat(), "quantity": _r(q, 3)}
                    for i, q in enumerate(history)
                ],
                "forecast": [
                    {
                        "date": (first_day + timedelta(days=i)).isoformat(),
                        "quantity": _r(fc.daily[i], 3),
                        "lower": _r(fc.lower[i], 3),
                        "upper": _r(fc.upper[i], 3),
                    }
                    for i in range(horizon)
                ],
                "models": [
                    {"name": name, "wape": _r(score, 3), "selected": name == fc.model}
                    for name, score in fc.scores.items()
                ],
                "evidence": {
                    "history_days": days,
                    "total_demand": _r(total, 3),
                    "active_days": sum(1 for q in history if q > 0),
                    "weekly_demand": _r(fc.mean_daily * 7),
                    "holdout_days": fc.holdout_days,
                },
                "ml_model": _ml_info(ml_models),
            }
        )


__all__ = ["ForecastView", "HealthView", "ReplenishmentView", "Decimal"]
