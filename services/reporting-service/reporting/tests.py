import json
import tempfile
from datetime import datetime
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIRequestFactory, force_authenticate

from eventing.consumer import process_delivery
from eventing.models import InboxEvent
from reporting.handlers import handle_event
from reporting.models import EventFact
from reporting.views import SalesOverviewView, SalesTrendView, TopProductsView


class EventConsumerTests(TestCase):
    @override_settings(EVENT_CONSUMER_NAME="reporting-tests-v1")
    def test_delivery_is_processed_once_per_consumer(self):
        event_id = str(uuid4())
        envelope = {
            "event_id": event_id,
            "event_type": "sales.invoice.issued",
            "occurred_at": "2026-12-04T10:00:00+00:00",
            "payload": {"company_id": 41, "invoice_id": 7, "total": "125.00"},
        }
        calls = []

        self.assertTrue(process_delivery(json.dumps(envelope).encode(), lambda *args: calls.append(args)))
        self.assertFalse(process_delivery(json.dumps(envelope).encode(), lambda *args: calls.append(args)))

        self.assertEqual(len(calls), 1)
        self.assertEqual(InboxEvent.objects.filter(event_id=event_id, consumer="reporting-tests-v1").count(), 1)
        self.assertIsNotNone(InboxEvent.objects.get(event_id=event_id).processed_at)

    @override_settings(EVENT_CONSUMER_NAME="reporting-tests-rollback")
    def test_failed_handler_rolls_back_inbox_receipt(self):
        envelope = {
            "event_id": str(uuid4()),
            "event_type": "sales.invoice.issued",
            "payload": {"company_id": 41},
        }

        def fail(*args):
            raise RuntimeError("projection unavailable")

        with self.assertRaises(RuntimeError):
            process_delivery(json.dumps(envelope).encode(), fail)
        self.assertFalse(InboxEvent.objects.filter(event_id=envelope["event_id"]).exists())

    def test_rejects_malformed_event_envelope(self):
        with self.assertRaises(ValueError):
            process_delivery(json.dumps({"event_type": "sales.invoice.issued"}).encode(), lambda *args: None)


class ReportingProjectionTests(TestCase):
    def test_handler_persists_company_scoped_event_fact(self):
        event_id = str(uuid4())
        envelope = {
            "event_id": event_id,
            "occurred_at": "2026-12-04T10:00:00+00:00",
        }
        payload = {"company_id": 41, "invoice_id": 7, "total": "125.00"}

        handle_event("sales.invoice.issued", payload, envelope)

        fact = EventFact.objects.get(event_id=event_id)
        self.assertEqual(fact.company_id, 41)
        self.assertEqual(fact.event_type, "sales.invoice.issued")
        self.assertEqual(fact.payload["total"], "125.00")

    def test_handler_ignores_events_without_tenant(self):
        handle_event("system.heartbeat", {}, {"event_id": str(uuid4())})
        self.assertEqual(EventFact.objects.count(), 0)

    def test_handler_rejects_reportable_events_without_tenant(self):
        with self.assertRaises(ValueError):
            handle_event("sales.invoice.issued", {}, {"event_id": str(uuid4())})
        self.assertEqual(EventFact.objects.count(), 0)

    def test_handler_rejects_naive_event_timestamps(self):
        with self.assertRaises(ValueError):
            handle_event("sales.invoice.issued", {"company_id": 41}, {"event_id": str(uuid4()), "occurred_at": "2026-12-04T10:00:00"})
        self.assertEqual(EventFact.objects.count(), 0)



class ReportingHistoricalVoidTests(TestCase):
    def test_invoice_voided_after_period_is_excluded_from_sales_reports(self):
        issued_at = timezone.make_aware(datetime(2026, 12, 4, 10, 0, 0))
        voided_at = timezone.make_aware(datetime(2026, 12, 5, 10, 0, 0))
        EventFact.objects.create(
            event_id=uuid4(),
            event_type="sales.invoice.issued",
            company_id=41,
            occurred_at=issued_at,
            payload={
                "invoice_id": 700,
                "total": "125.00",
                "subtotal": "100.00",
                "items": [{
                    "product_id": 9,
                    "product_name": "Widget",
                    "sku": "W-9",
                    "quantity": "2",
                    "subtotal": "100.00",
                }],
            },
        )
        EventFact.objects.create(
            event_id=uuid4(),
            event_type="sales.invoice.voided",
            company_id=41,
            occurred_at=voided_at,
            payload={"invoice_id": 700},
        )

        user = SimpleNamespace(
            is_authenticated=True,
            company_id=41,
            permissions={"VIEW_INVOICES"},
        )
        factory = APIRequestFactory()

        for view in (SalesOverviewView, SalesTrendView, TopProductsView):
            request = factory.get(
                "/api/reports/test/",
                {"date_from": "2026-12-04", "date_to": "2026-12-04"},
            )
            force_authenticate(request, user=user)
            response = view.as_view()(request)
            self.assertEqual(response.status_code, 200)

            if view is SalesOverviewView:
                self.assertEqual(response.data["invoice_count"], 0)
                self.assertEqual(response.data["invoiced"], 0)
            elif view is SalesTrendView:
                self.assertEqual(response.data["results"], [])
            else:
                self.assertEqual(response.data["results"], [])


class ReportingArchiveImportTests(TestCase):
    def _archive(self, envelope):
        temporary = tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", suffix=".jsonl", delete=False)
        temporary.write(json.dumps(envelope) + "\n")
        temporary.close()
        self.addCleanup(Path(temporary.name).unlink, missing_ok=True)
        return temporary.name

    def _envelope(self, **overrides):
        envelope = {
            "event_id": str(uuid4()),
            "event_type": "sales.invoice.issued",
            "occurred_at": "2026-12-04T10:00:00+00:00",
            "payload": {"company_id": 41, "invoice_id": 700, "total": "125.00"},
        }
        envelope.update(overrides)
        return envelope

    def test_archive_import_defaults_to_read_only_dry_run(self):
        envelope = self._envelope()
        path = self._archive(envelope)
        output = StringIO()

        call_command("import_reporting_event_archive", path, stdout=output)

        self.assertEqual(EventFact.objects.count(), 0)
        self.assertIn("DRY RUN", output.getvalue())
        self.assertIn("eligible=1", output.getvalue())

    def test_archive_import_is_idempotent_and_preserves_original_timestamp(self):
        envelope = self._envelope()
        path = self._archive(envelope)

        call_command("import_reporting_event_archive", path, "--commit")
        call_command("import_reporting_event_archive", path, "--commit")

        fact = EventFact.objects.get(event_id=envelope["event_id"])
        self.assertEqual(fact.company_id, 41)
        self.assertEqual(fact.occurred_at.isoformat(), "2026-12-04T10:00:00+00:00")
        self.assertEqual(EventFact.objects.count(), 1)

    def test_archive_import_rejects_naive_timestamps(self):
        envelope = self._envelope(occurred_at="2026-12-04T10:00:00")
        path = self._archive(envelope)

        with self.assertRaises(CommandError):
            call_command("import_reporting_event_archive", path, "--commit")

        self.assertEqual(EventFact.objects.count(), 0)

    def test_archive_import_ignores_non_reporting_event_types(self):
        envelope = self._envelope(event_type="auth.user.created")
        path = self._archive(envelope)
        output = StringIO()

        call_command("import_reporting_event_archive", path, "--commit", stdout=output)

        self.assertEqual(EventFact.objects.count(), 0)
        self.assertIn("ignored_non_reporting=1", output.getvalue())

    def test_archive_import_rejects_conflicting_existing_event_id(self):
        envelope = self._envelope()
        path = self._archive(envelope)
        EventFact.objects.create(
            event_id=envelope["event_id"],
            event_type="sales.invoice.issued",
            company_id=41,
            occurred_at=timezone.make_aware(datetime(2026, 12, 4, 10, 0, 0)),
            payload={"company_id": 41, "invoice_id": 700, "total": "100.00"},
        )

        with self.assertRaises(CommandError):
            call_command("import_reporting_event_archive", path, "--commit")

        self.assertEqual(EventFact.objects.count(), 1)





class InventorySummaryDateRangeTests(TestCase):
    def test_inventory_summary_respects_requested_date_range(self):
        from datetime import datetime
        from types import SimpleNamespace
        from rest_framework.test import APIRequestFactory, force_authenticate
        from django.utils import timezone
        from reporting.views import InventorySummaryView

        EventFact.objects.create(
            event_id=uuid4(),
            event_type="inventory.stock_in.completed",
            company_id=41,
            occurred_at=timezone.make_aware(datetime(2026, 12, 3, 12, 0, 0)),
            payload={"product_id": 1, "quantity": "5"},
        )
        EventFact.objects.create(
            event_id=uuid4(),
            event_type="inventory.stock_in.completed",
            company_id=41,
            occurred_at=timezone.make_aware(datetime(2026, 12, 4, 12, 0, 0)),
            payload={"product_id": 1, "quantity": "7"},
        )
        user = SimpleNamespace(
            is_authenticated=True,
            company_id=41,
            permissions={"VIEW_STOCK"},
        )
        request = APIRequestFactory().get(
            "/api/reports/inventory/summary/",
            {"date_from": "2026-12-04", "date_to": "2026-12-04"},
        )
        force_authenticate(request, user=user)

        response = InventorySummaryView.as_view()(request)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["units_received"], 7)
        self.assertEqual(response.data["date_from"].isoformat(), "2026-12-04")


class ReportingTenantIsolationTests(TestCase):
    """Every reporting endpoint must scope projections to the authenticated tenant."""

    def setUp(self):
        EventFact.objects.create(
            event_id=uuid4(),
            event_type="sales.invoice.issued",
            company_id=99,
            occurred_at=timezone.make_aware(datetime(2026, 12, 4, 10, 0, 0)),
            payload={
                "invoice_id": 990,
                "total": "999.00",
                "subtotal": "999.00",
                "items": [{
                    "product_id": 999,
                    "product_name": "Other tenant product",
                    "sku": "OTHER-999",
                    "quantity": "9",
                    "subtotal": "999.00",
                }],
            },
        )
        EventFact.objects.create(
            event_id=uuid4(),
            event_type="inventory.stock_in.completed",
            company_id=99,
            occurred_at=timezone.make_aware(datetime(2026, 12, 4, 10, 0, 0)),
            payload={"product_id": 999, "quantity": "9"},
        )
        EventFact.objects.create(
            event_id=uuid4(),
            event_type="purchases.order.submitted",
            company_id=99,
            occurred_at=timezone.make_aware(datetime(2026, 12, 4, 10, 0, 0)),
            payload={
                "order_id": 990,
                "currency": "MAD",
                "subtotal": "999.00",
                "discount": "0.00",
                "total": "999.00",
            },
        )

    def _request(self, view, permission, path):
        user = SimpleNamespace(
            is_authenticated=True,
            company_id=41,
            permissions={permission, "VIEW_REPORTS", "VIEW_INVOICES", "VIEW_STOCK", "VIEW_PURCHASES"},
        )
        request = APIRequestFactory().get(
            path,
            {"date_from": "2026-12-04", "date_to": "2026-12-04"},
        )
        force_authenticate(request, user=user)
        return view.as_view()(request)

    def test_sales_reports_do_not_expose_another_tenants_events(self):
        for view in (SalesOverviewView, SalesTrendView, TopProductsView):
            response = self._request(view, "VIEW_INVOICES", "/api/reports/sales/")
            self.assertEqual(response.status_code, 200)
            if view is SalesOverviewView:
                self.assertEqual(response.data["invoice_count"], 0)
                self.assertEqual(response.data["invoiced"], 0)
            else:
                self.assertEqual(response.data["results"], [])

    def test_inventory_report_does_not_expose_another_tenants_events(self):
        from reporting.views import InventorySummaryView

        response = self._request(
            InventorySummaryView, "VIEW_STOCK", "/api/reports/inventory/summary/"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["units_received"], 0)
        self.assertEqual(response.data["tracked_products"], 0)

    def test_purchases_report_does_not_expose_another_tenants_events(self):
        from reporting.views import PurchasesSummaryView

        response = self._request(
            PurchasesSummaryView, "VIEW_PURCHASES", "/api/reports/purchases/summary/"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["order_count"], 0)
        self.assertEqual(response.data["ordered_totals_by_currency"], [])


class ReportingArchiveWorkerTests(TestCase):
    @override_settings(
        RABBITMQ_URL="amqp://guest:guest@localhost:5672/%2F",
        EVENT_EXCHANGE="stockflow.events",
    )
    def test_archive_worker_persists_event_before_acknowledging_delivery(self):
        class FakeChannel:
            def __init__(self):
                self.callback = None
                self.acknowledged = []

            def exchange_declare(self, **kwargs):
                pass

            def queue_declare(self, **kwargs):
                pass

            def queue_bind(self, **kwargs):
                pass

            def confirm_delivery(self):
                pass

            def basic_qos(self, **kwargs):
                pass

            def basic_consume(self, queue, on_message_callback):
                self.callback = on_message_callback

            def start_consuming(self):
                method = SimpleNamespace(delivery_tag=17)
                properties = SimpleNamespace(message_id="archive-test")
                envelope = {
                    "event_id": str(uuid4()),
                    "event_type": "sales.invoice.issued",
                    "occurred_at": "2026-12-04T10:00:00+00:00",
                    "payload": {"company_id": 41, "invoice_id": 7},
                }
                self.callback(self, method, properties, json.dumps(envelope).encode())
                self.envelope = envelope
                raise KeyboardInterrupt

            def basic_ack(self, delivery_tag):
                self.acknowledged.append(delivery_tag)

            def basic_nack(self, **kwargs):
                raise AssertionError("A successfully persisted event must not be requeued")

        channel = FakeChannel()
        connection = SimpleNamespace(
            channel=lambda: channel,
            is_open=True,
            close=lambda: None,
        )
        with tempfile.TemporaryDirectory() as directory:
            archive = Path(directory) / "events.jsonl"
            with patch("eventing.management.commands.archive_events.pika.BlockingConnection", return_value=connection):
                call_command("archive_events", "--path", str(archive), stdout=StringIO())

            self.assertEqual(channel.acknowledged, [17])
            records = [json.loads(line) for line in archive.read_text(encoding="utf-8").splitlines()]
            self.assertEqual(records, [channel.envelope])

    @override_settings(
        RABBITMQ_URL="amqp://guest:guest@localhost:5672/%2F",
        EVENT_EXCHANGE="stockflow.events",
    )
    def test_archive_worker_retains_malformed_delivery_separately(self):
        class FakeChannel:
            def __init__(self):
                self.callback = None
                self.acknowledged = []

            def exchange_declare(self, **kwargs):
                pass

            def queue_declare(self, **kwargs):
                pass

            def queue_bind(self, **kwargs):
                pass

            def confirm_delivery(self):
                pass

            def basic_qos(self, **kwargs):
                pass

            def basic_consume(self, queue, on_message_callback):
                self.callback = on_message_callback

            def start_consuming(self):
                self.callback(
                    self,
                    SimpleNamespace(delivery_tag=18),
                    SimpleNamespace(message_id="malformed"),
                    b"not-json",
                )
                raise KeyboardInterrupt

            def basic_ack(self, delivery_tag):
                self.acknowledged.append(delivery_tag)

            def basic_nack(self, **kwargs):
                raise AssertionError("Malformed event was durably retained")

        channel = FakeChannel()
        connection = SimpleNamespace(
            channel=lambda: channel,
            is_open=True,
            close=lambda: None,
        )
        with tempfile.TemporaryDirectory() as directory:
            archive = Path(directory) / "events.jsonl"
            invalid_archive = archive.with_suffix(".jsonl.invalid.jsonl")
            with patch("eventing.management.commands.archive_events.pika.BlockingConnection", return_value=connection):
                call_command("archive_events", "--path", str(archive), stdout=StringIO())

            self.assertEqual(channel.acknowledged, [18])
            record = json.loads(invalid_archive.read_text(encoding="utf-8").splitlines()[0])
            self.assertEqual(record["message_id"], "malformed")
            self.assertEqual(record["raw_base64"], "bm90LWpzb24=")


@override_settings(AUTH_SERVICE_SHARED_SECRET="svc-secret")
class InternalEventFactsTests(TestCase):
    def setUp(self):
        for index, event_type in enumerate(["sales.invoice.issued", "inventory.stock_out.completed", "sales.invoice.issued"]):
            EventFact.objects.create(
                event_id=uuid4(),
                event_type=event_type,
                company_id=1,
                occurred_at=timezone.now(),
                payload={"company_id": 1, "n": index},
            )

    def test_requires_the_service_secret(self):
        self.assertEqual(self.client.get("/api/reports/internal/facts/").status_code, 403)
        response = self.client.get("/api/reports/internal/facts/", HTTP_X_SERVICE_TOKEN="wrong")
        self.assertEqual(response.status_code, 403)

    def test_pages_by_id_and_filters_by_type(self):
        url = "/api/reports/internal/facts/?types=sales.invoice.issued&limit=1"
        first = self.client.get(url, HTTP_X_SERVICE_TOKEN="svc-secret").json()
        self.assertEqual(len(first["results"]), 1)
        self.assertIsNotNone(first["next_after_id"])
        second = self.client.get(
            f"{url}&after_id={first['next_after_id']}", HTTP_X_SERVICE_TOKEN="svc-secret"
        ).json()
        self.assertEqual(second["results"][0]["payload"]["n"], 2)
        self.assertEqual(second["results"][0]["event_type"], "sales.invoice.issued")
