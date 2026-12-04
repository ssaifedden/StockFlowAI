import json
from uuid import uuid4

from django.test import TestCase, override_settings

from eventing.consumer import process_delivery
from eventing.models import InboxEvent
from reporting.handlers import handle_event
from reporting.models import EventFact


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
