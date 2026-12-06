import json
from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIRequestFactory, force_authenticate

from stockflow_common.authentication import Principal
from ai.forecasting import croston_sba, forecast, moving_average, safety_stock, seasonal_ses, wape
from ai.handlers import handle_event
from ai.models import DemandEvent, PurchaseLine, ReceiptSample
from ai.replenishment import plan
from ai.views import ForecastView, ReplenishmentView
from eventing.consumer import process_delivery


class ForecastModelTests(TestCase):
    def test_moving_average_uses_last_four_weeks(self):
        history = [10.0] * 30 + [2.0] * 28
        self.assertEqual(moving_average(history, 3, 0), [2.0, 2.0, 2.0])

    def test_weekday_pattern_is_learned(self):
        # Sells 7 units every Monday (weekday 0), nothing otherwise, for 12 weeks.
        history = [7.0 if day % 7 == 0 else 0.0 for day in range(84)]
        predicted = seasonal_ses(history, 7, 0)
        self.assertEqual(predicted.index(max(predicted)), 0)
        self.assertAlmostEqual(sum(predicted), 7.0, delta=1.5)

    def test_croston_rate_for_intermittent_demand(self):
        history = [0, 0, 0, 4] * 20  # 4 units every 4 days = 1 unit/day
        rate = croston_sba([float(q) for q in history], 1, 0)[0]
        self.assertAlmostEqual(rate, 0.95, delta=0.1)  # SBA shrinks slightly below 1

    def test_accuracy_is_measured_on_weekly_totals(self):
        history = [1.0] * 56 + [2.0] * 28  # demand doubled in the last four weeks
        result = forecast(history, 7, 0)
        self.assertAlmostEqual(result.scores["moving_average"], 0.5)  # predicts 7/week, actual 14/week

    def test_wape_ignores_zero_actual_windows(self):
        self.assertIsNone(wape([0, 0], [1, 1]))
        self.assertAlmostEqual(wape([2, 2], [1, 3]), 0.5)

    def test_best_model_wins_the_backtest(self):
        history = [7.0 if day % 7 == 0 else 0.0 for day in range(84)]
        result = forecast(history, 14, 0)
        self.assertEqual(result.model, "seasonal_ses")
        self.assertEqual(result.holdout_days, 28)
        # Same weekly totals, so the weekly WAPE ties and the daily error decides.
        self.assertAlmostEqual(result.scores["seasonal_ses"], result.scores["moving_average"])
        self.assertTrue(all(lo <= q <= hi for lo, q, hi in zip(result.lower, result.daily, result.upper)))

    def test_short_history_falls_back_to_baseline(self):
        result = forecast([1.0] * 50, 7, 0)
        self.assertEqual(result.model, "moving_average")
        self.assertIsNone(result.wape)

    def test_safety_stock_formula(self):
        self.assertAlmostEqual(safety_stock(2.0, 9), 1.645 * 2.0 * 3)


class PlanTests(TestCase):
    base = dict(minimum_stock=0.0, daily_sd=1.0, lead_time_days=4.0, review_days=14, lead_time_assumed=False)

    def test_orders_up_to_target_below_reorder_point(self):
        result = plan(on_hand=5.0, on_order=0.0, daily_demand=2.0, **self.base)
        # SS = 1.645·1·2 = 3.29; ROP = 8 + 3.29; S = 2·18 + 3.29 = 39.29 → 39.29 − 5 = 34.29 → 35
        self.assertAlmostEqual(result.reorder_point, 11.29, places=2)
        self.assertEqual(result.suggested_quantity, 35)
        self.assertEqual(result.risk, "HIGH")  # 5 < 2·4: runs out before a delivery
        self.assertIn("STOCKOUT_BEFORE_DELIVERY", result.reasons)
        self.assertAlmostEqual(result.days_of_stock, 2.5)

    def test_on_order_stock_counts(self):
        result = plan(on_hand=5.0, on_order=40.0, daily_demand=2.0, **self.base)
        self.assertEqual(result.suggested_quantity, 0)
        self.assertEqual(result.risk, "LOW")

    def test_no_demand_but_below_minimum(self):
        params = {**self.base, "minimum_stock": 10.0}
        result = plan(on_hand=4.0, on_order=0.0, daily_demand=0.0, **params)
        self.assertEqual(result.suggested_quantity, 6)
        self.assertEqual(result.risk, "MEDIUM")
        self.assertIn("BELOW_MINIMUM", result.reasons)

    def test_no_demand(self):
        result = plan(on_hand=4.0, on_order=0.0, daily_demand=0.0, **self.base)
        self.assertEqual((result.risk, result.suggested_quantity), ("NO_DEMAND", 0))


def envelope(event_type, payload, when):
    return {"event_id": str(uuid4()), "event_type": event_type, "occurred_at": when.isoformat(), "payload": payload}


class HandlerTests(TestCase):
    def apply(self, event_type, payload, when=None):
        env = envelope(event_type, payload, when or timezone.now())
        handle_event(event_type, payload, env)

    def test_only_sales_stock_movements_are_demand(self):
        items = [{"product_id": 1, "quantity": "3.000"}]
        self.apply("inventory.stock_out.completed", {"company_id": 1, "items": items, "idempotency_key": "sales-order-5-confirm-v1"})
        self.apply("inventory.stock_out.completed", {"company_id": 1, "items": items, "idempotency_key": "transfer-9"})
        self.apply("inventory.stock_in.completed", {"company_id": 1, "items": items, "idempotency_key": "sales-order-5-cancel-v1"})
        self.apply("inventory.stock_in.completed", {"company_id": 1, "items": items, "idempotency_key": "purchase-receipt-1-x"})
        self.assertEqual(sorted(float(q) for q in DemandEvent.objects.values_list("quantity", flat=True)), [-3.0, 3.0])

    def test_purchase_lifecycle_tracks_on_order_and_lead_time(self):
        approved = timezone.now() - timedelta(days=6)
        self.apply(
            "purchases.order.approved",
            {"company_id": 1, "order_id": 7, "supplier_id": 3, "items": [{"product_id": 1, "quantity": "10", "unit_cost": "50.00"}]},
            approved,
        )
        self.apply(
            "purchases.goods_receipt.completed",
            {"company_id": 1, "order_id": 7, "receipt_id": 70, "items": [{"product_id": 1, "quantity": "4"}]},
            approved + timedelta(days=4),
        )
        line = PurchaseLine.objects.get()
        self.assertEqual((float(line.received_quantity), line.status), (4.0, "OPEN"))
        self.assertAlmostEqual(ReceiptSample.objects.get().lead_days, 4.0)
        self.apply(
            "purchases.goods_receipt.completed",
            {"company_id": 1, "order_id": 7, "receipt_id": 71, "items": [{"product_id": 1, "quantity": "6"}]},
        )
        self.assertEqual(PurchaseLine.objects.get().status, "CLOSED")

    def test_event_without_company_is_rejected(self):
        with self.assertRaises(ValueError):
            handle_event("purchases.order.cancelled", {"order_id": 1}, {})

    @override_settings(EVENT_CONSUMER_NAME="ai-tests-v1")
    def test_inbox_applies_each_event_once(self):
        payload = {"company_id": 1, "items": [{"product_id": 2, "quantity": "1"}], "idempotency_key": "sales-order-1-confirm-v1"}
        body = json.dumps(envelope("inventory.stock_out.completed", payload, timezone.now())).encode()
        self.assertTrue(process_delivery(body))
        self.assertFalse(process_delivery(body))
        self.assertEqual(DemandEvent.objects.count(), 1)


def principal(company_id=1, permissions=("VIEW_STOCK",)):
    return Principal(1, company_id, "m@example.test", "Manager", ("MANAGER",), frozenset(permissions))


@override_settings(AI_HISTORY_DAYS=90, AI_REVIEW_DAYS=14, AI_DEFAULT_LEAD_TIME_DAYS=7)
class ApiTests(TestCase):
    def setUp(self):
        now = timezone.now()
        for day in range(84):  # 2 units a day for product 1, company 1
            DemandEvent.objects.create(company_id=1, product_id=1, quantity=2, occurred_at=now - timedelta(days=day))
        DemandEvent.objects.create(company_id=2, product_id=1, quantity=500, occurred_at=now)  # other tenant
        PurchaseLine.objects.create(
            company_id=1, order_id=1, supplier_id=3, product_id=1, quantity=10, received_quantity=10,
            unit_cost=40, approved_at=now - timedelta(days=30), status="CLOSED",
        )
        ReceiptSample.objects.create(
            company_id=1, supplier_id=3, order_id=1, receipt_id=1,
            approved_at=now - timedelta(days=30), received_at=now - timedelta(days=25),
        )

    def call(self, view, path, user, **kwargs):
        request = APIRequestFactory().get(path)
        force_authenticate(request, user=user, token={"token": "t"})
        return view.as_view()(request, **kwargs)

    @patch("ai.views.clients")
    def test_replenishment_uses_measured_lead_time_and_own_company_only(self, clients):
        clients.products.return_value = [{"id": 1, "name": "Écran", "sku": "S1", "unit": "u", "purchase_price": "35", "is_active": True}]
        clients.stock_balances.return_value = [{"product_id": 1, "quantity": "6.000", "minimum_stock": "2.000"}]
        clients.suppliers.return_value = [{"id": 3, "name": "MID", "lead_time_days": 12}]
        data = self.call(ReplenishmentView, "/api/ai/replenishment/", principal()).data
        item = data["items"][0]
        self.assertEqual((item["lead_time_source"], item["lead_time_days"], item["lead_time_samples"]), ("MEASURED", 5.0, 1))
        self.assertAlmostEqual(item["avg_daily_demand"], 2.0, delta=0.3)  # the 500 units of company 2 are ignored
        self.assertEqual(item["risk"], "HIGH")
        self.assertGreater(item["suggested_quantity"], 30)
        self.assertEqual(item["unit_cost"], 40.0)  # last purchase cost, not the catalogue price
        self.assertEqual(data["summary"]["suggested_lines"], 1)

    def test_requires_view_stock(self):
        response = self.call(ReplenishmentView, "/api/ai/replenishment/", principal(permissions=()))
        self.assertEqual(response.status_code, 403)

    @patch("ai.views.clients")
    def test_forecast_shape(self, clients):
        clients.product.return_value = {"id": 1}
        data = self.call(ForecastView, "/api/ai/forecast/1/", principal(), product_id=1).data
        self.assertEqual(len(data["history"]), 90)
        self.assertEqual(len(data["forecast"]), 28)
        self.assertEqual(sum(1 for m in data["models"] if m["selected"]), 1)
        self.assertEqual(data["evidence"]["active_days"], 84)
