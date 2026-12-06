from django.test import SimpleTestCase
from rest_framework.test import APIClient


class ServiceHealthTests(SimpleTestCase):
    def test_health_endpoint_is_public_and_identifies_service(self):
        response = APIClient().get("/health/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["service"], "sales-service")
        self.assertEqual(response.data["status"], "ok")


from datetime import timedelta
from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone

from eventing.models import OutboxEvent, SagaExecution
from sales.models import SalesOrder, SalesOrderItem
from sales.sagas import execute_sales_order_saga, start_sales_order_saga


class SalesOrderSagaTests(TestCase):
    def make_pending_order(self):
        order = SalesOrder.objects.create(
            company_id=41,
            customer_id=9,
            order_number="SO-SAGA-001",
            status=SalesOrder.Status.CONFIRMATION_PENDING,
            created_by=7,
        )
        SalesOrderItem.objects.create(
            order=order,
            product_id=55,
            quantity="2.000",
            unit_price="10.00",
            subtotal="20.00",
        )
        return order

    @patch("sales.sagas.inventory_stock_many", return_value={"operation_id": 501})
    @patch("sales.sagas.inventory_default_warehouse", return_value={"warehouse_id": 3})
    @patch("sales.sagas.inventory_stock_operation", return_value={"found": False})
    def test_confirmation_saga_commits_stock_and_order_once(
        self, stock_operation, default_warehouse, stock_many
    ):
        order = self.make_pending_order()
        saga = start_sales_order_saga(
            order=order, company_id=41, user_id=7, action="CONFIRM"
        )

        completed = execute_sales_order_saga(saga.pk)

        order.refresh_from_db()
        self.assertEqual(completed.status, SagaExecution.Status.COMPLETED)
        self.assertEqual(order.status, SalesOrder.Status.CONFIRMED)
        stock_many.assert_called_once()
        self.assertTrue(OutboxEvent.objects.filter(
            event_type="sales.order.confirmed",
            payload__order_id=order.pk,
        ).exists())

    @patch("sales.sagas.inventory_stock_many", side_effect=RuntimeError("Inventory timeout"))
    @patch("sales.sagas.inventory_default_warehouse", return_value={"warehouse_id": 3})
    @patch("sales.sagas.inventory_stock_operation", return_value={"found": False})
    def test_inventory_failure_persists_retry_without_confirming_order(
        self, stock_operation, default_warehouse, stock_many
    ):
        order = self.make_pending_order()
        saga = start_sales_order_saga(
            order=order, company_id=41, user_id=7, action="CONFIRM"
        )

        retrying = execute_sales_order_saga(saga.pk)

        order.refresh_from_db()
        self.assertEqual(retrying.status, SagaExecution.Status.RETRY)
        self.assertEqual(retrying.attempts, 1)
        self.assertIn("Inventory timeout", retrying.last_error)
        self.assertEqual(order.status, SalesOrder.Status.CONFIRMATION_PENDING)


    @patch("sales.sagas.inventory_stock_many", return_value={"operation_id": 502})
    @patch("sales.sagas.inventory_stock_operation", return_value={"found": True, "warehouse_id": 3})
    def test_cancellation_saga_compensates_inventory_and_completes(
        self, stock_operation, stock_many
    ):
        order = self.make_pending_order()
        order.status = SalesOrder.Status.CANCELLATION_PENDING
        order.save(update_fields=["status", "updated_at"])
        saga = start_sales_order_saga(
            order=order, company_id=41, user_id=7, action="CANCEL"
        )

        completed = execute_sales_order_saga(saga.pk)

        order.refresh_from_db()
        self.assertEqual(completed.status, SagaExecution.Status.COMPLETED)
        self.assertEqual(order.status, SalesOrder.Status.CANCELLED)
        stock_many.assert_called_once()
        self.assertEqual(stock_many.call_args.kwargs["direction"], "IN")
        self.assertEqual(
            stock_many.call_args.kwargs["idempotency_key"],
            f"sales-order-{order.pk}-cancel-v1",
        )
        self.assertTrue(OutboxEvent.objects.filter(
            event_type="sales.order.cancelled",
            payload__order_id=order.pk,
        ).exists())


    @patch("sales.sagas.execute_sales_order_saga")
    def test_reconciler_backfills_preexisting_pending_orders(self, execute_saga):
        order = self.make_pending_order()

        from sales.sagas import process_due_sales_sagas
        processed = process_due_sales_sagas(batch_size=10)

        saga = SagaExecution.objects.get(
            idempotency_key=f"sales-order-{order.pk}-confirm-v1"
        )
        self.assertEqual(processed, 1)
        self.assertEqual(saga.status, SagaExecution.Status.PENDING)
        execute_saga.assert_called_once_with(saga.pk)


    @patch("sales.sagas.inventory_stock_many")
    def test_retry_backoff_cannot_be_bypassed_by_direct_execution(self, stock_many):
        order = self.make_pending_order()
        saga = start_sales_order_saga(
            order=order, company_id=41, user_id=7, action="CONFIRM"
        )
        saga.status = SagaExecution.Status.RETRY
        saga.attempts = 2
        saga.next_attempt_at = timezone.now() + timedelta(hours=1)
        saga.save(update_fields=["status", "attempts", "next_attempt_at"])

        result = execute_sales_order_saga(saga.pk)

        self.assertEqual(result.status, SagaExecution.Status.RETRY)
        self.assertEqual(result.attempts, 2)
        stock_many.assert_not_called()

    @patch("sales.sagas.execute_sales_order_saga")
    def test_reconciler_does_not_reset_exhausted_failed_saga(self, execute_saga):
        order = self.make_pending_order()
        saga = start_sales_order_saga(
            order=order, company_id=41, user_id=7, action="CONFIRM"
        )
        saga.status = SagaExecution.Status.FAILED
        saga.attempts = 12
        saga.last_error = "retry budget exhausted"
        saga.save(update_fields=["status", "attempts", "last_error"])

        from sales.sagas import process_due_sales_sagas
        processed = process_due_sales_sagas(batch_size=10)

        saga.refresh_from_db()
        self.assertEqual(processed, 0)
        self.assertEqual(saga.status, SagaExecution.Status.FAILED)
        self.assertEqual(saga.attempts, 12)
        self.assertEqual(saga.last_error, "retry budget exhausted")
        execute_saga.assert_not_called()


class InternalCallEncodingTests(SimpleTestCase):
    """Sagas send DecimalField quantities straight from .values(): they must encode."""

    def test_decimal_quantities_are_sent_as_json_strings(self):
        import json
        from decimal import Decimal
        from sales import integrations

        captured = {}

        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def read(self):
                return b"{}"

        def fake_urlopen(request, timeout=None):
            captured["body"] = json.loads(request.data.decode())
            return FakeResponse()

        with patch("sales.integrations.urllib.request.urlopen", fake_urlopen):
            integrations.inventory_stock_many(
                direction="OUT", company_id=1, warehouse_id=2,
                items=[{"product_id": 3, "quantity": Decimal("4.000")}],
                idempotency_key="k", created_by=None, reference="r", notes="",
            )
        self.assertEqual(captured["body"]["items"], [{"product_id": 3, "quantity": "4.000"}])


class InvoiceTaxTests(SimpleTestCase):
    def test_vat_is_charged_per_rate_on_the_amount_after_discount(self):
        from decimal import Decimal as D
        from sales.services import calculate_invoice_tax

        # 1 000 at 20 % and 500 at 10 %, discount 150 spread 100 / 50.
        amounts, total = calculate_invoice_tax([(D("1000.00"), D("20")), (D("500.00"), D("10"))], D("150.00"))
        self.assertEqual(amounts, [D("180.00"), D("45.00")])
        self.assertEqual(total, D("225.00"))

    def test_rounding_remainder_of_the_discount_goes_to_the_last_line(self):
        from decimal import Decimal as D
        from sales.services import calculate_invoice_tax

        amounts, total = calculate_invoice_tax(
            [(D("10.00"), D("20")), (D("10.00"), D("20")), (D("10.00"), D("20"))], D("10.00"))
        # Net bases 6.67 + 6.67 + 6.66 = 20.00 → VAT 1.33 + 1.33 + 1.33
        self.assertEqual(total, D("4.00") - D("0.01"))
        self.assertEqual(len(amounts), 3)

    def test_rejects_invalid_rates(self):
        from decimal import Decimal as D
        from sales.services import calculate_invoice_tax

        with self.assertRaises(ValueError):
            calculate_invoice_tax([(D("10.00"), D("120"))], D("0"))
