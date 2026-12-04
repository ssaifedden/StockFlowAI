import json
from datetime import datetime
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from uuid import uuid4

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

import json
import tempfile
from pathlib import Path
from django.core.management import call_command, CommandError
from io import StringIO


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



class ReportingEventArchiveImportTests(TestCase):
    def test_archive_import_is_dry_run_by_default_and_idempotent_on_commit(self):
        event_id = str(uuid4())
        envelope = {
            "event_id": event_id,
            "event_type": "sales.invoice.issued",
            "occurred_at": "2026-12-04T10:00:00+00:00",
            "payload": {"company_id": 41, "invoice_id": 700, "total": "125.00"},
        }
        with TemporaryDirectory() as directory:
            archive = Path(directory) / "events.jsonl"
            archive.write_text(json.dumps(envelope) + ""\n", encoding="utf-8")

            call_command("import_reporting_event_archive", str(archive), stdout=StringIO())
            self.assertFalse(EventFact.objects.filter(event_id=event_id).exists())

            call_command(
                "import_reporting_event_archive",
                str(archive),
                "--commit",
                stdout=StringIO(),
            )
            self.assertTrue(EventFact.objects.filter(event_id=event_id).exists())

            call_command(
                "import_reporting_event_archive",
                str(archive),
                "--commit",
                stdout=StringIO(),
            )
            self.assertEqual(EventFact.objects.filter(event_id=event_id).count(), 1)

    def test_archive_import_rejects_naive_timestamps(self):
        envelope = {
            "event_id": str(uuid4()),
            "event_type": "sales.invoice.issued",
            "occurred_at": "2026-12-04T10:00:00",
            "payload": {"company_id": 41},
        }
        with TemporaryDirectory() as directory:
            archive = Path(directory) / "events.jsonl"
            archive.write_text(json.dumps(envelope) + ""\n", encoding="utf-8")
            with self.assertRaises(CommandError):
                call_command(
                    "import_reporting_event_archive",
                    str(archive),
                    stdout=StringIO(),
                )
