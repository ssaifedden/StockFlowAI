import json
from types import SimpleNamespace
from uuid import uuid4

from django.test import RequestFactory, TestCase, override_settings
from rest_framework.response import Response
from rest_framework.test import APIRequestFactory, force_authenticate

from eventing.audit import AuditOutboxMiddleware, audit_event_type, build_audit_payload
from eventing.consumer import process_delivery
from eventing.models import OutboxEvent

from stockflow_common.authentication import Principal
from .handlers import handle_event
from .models import AuditEvent
from .views import AuditEventListView


def principal(company_id=10, permissions=("VIEW_AUDIT_LOGS",), user_id=5):
    return Principal(user_id, company_id, "admin@example.com", "Admin", ("ADMIN",), frozenset(permissions))


def envelope(**payload_overrides):
    payload = {
        "service": "sales",
        "company_id": 10,
        "actor_id": 5,
        "actor_email": "admin@example.com",
        "action": "API.POST api/sales/orders",
        "resource": "api/sales/orders",
        "method": "POST",
        "path": "/api/sales/orders/",
        "status_code": 201,
        "request_id": "req-1",
        "ip_address": "10.0.0.8",
        "user_agent": "pytest",
        "occurred_at": "2026-12-05T09:30:00+00:00",
    }
    payload.update(payload_overrides)
    return {"event_id": str(uuid4()), "event_type": "audit.sales.api_mutation", "payload": payload}


class AuditHandlerTests(TestCase):
    @override_settings(EVENT_CONSUMER_NAME="audit-tests")
    def test_delivery_is_stored_once(self):
        env = envelope()
        body = json.dumps(env).encode()
        self.assertTrue(process_delivery(body, handle_event))
        self.assertFalse(process_delivery(body, handle_event))
        event = AuditEvent.objects.get()
        self.assertEqual(str(event.event_id), env["event_id"])
        self.assertEqual(event.source_service, "sales")
        self.assertEqual(event.status_code, 201)
        self.assertEqual(event.occurred_at.isoformat(), "2026-12-05T09:30:00+00:00")

    def test_invalid_payload_is_rejected(self):
        env = envelope(company_id="not-a-number")
        with self.assertRaises(ValueError):
            handle_event(env["event_type"], env["payload"], env)
        self.assertFalse(AuditEvent.objects.exists())

    def test_invalid_ip_is_dropped_not_fatal(self):
        env = envelope(ip_address="not-an-ip")
        handle_event(env["event_type"], env["payload"], env)
        self.assertIsNone(AuditEvent.objects.get().ip_address)

    def test_events_are_append_only(self):
        env = envelope()
        handle_event(env["event_type"], env["payload"], env)
        event = AuditEvent.objects.get()
        event.action = "tampered"
        with self.assertRaises(RuntimeError):
            event.save()
        with self.assertRaises(RuntimeError):
            event.delete()


class AuditListViewTests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        for overrides in (
            {"company_id": 10, "service": "sales", "method": "POST"},
            {"company_id": 10, "service": "catalog", "method": "PATCH", "action": "API.PATCH api/catalog/products"},
            {"company_id": 99, "service": "sales", "method": "POST"},
        ):
            env = envelope(**overrides)
            handle_event(env["event_type"], env["payload"], env)

    def get(self, user, **params):
        request = self.factory.get("/api/audit/events/", params)
        force_authenticate(request, user=user)
        return AuditEventListView.as_view()(request)

    def test_results_are_company_scoped(self):
        response = self.get(principal())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 2)
        self.assertTrue(all(row["company_id"] == 10 for row in response.data["results"]))

    def test_permission_is_required(self):
        self.assertEqual(self.get(principal(permissions=())).status_code, 403)

    def test_filters(self):
        self.assertEqual(self.get(principal(), service="catalog").data["count"], 1)
        self.assertEqual(self.get(principal(), method="patch").data["count"], 1)
        self.assertEqual(self.get(principal(), action="catalog").data["count"], 1)

    def test_pagination(self):
        first = self.get(principal(), limit=1)
        self.assertTrue(first.data["has_more"])
        second = self.get(principal(), limit=1, offset=1)
        self.assertFalse(second.data["has_more"])
        self.assertNotEqual(first.data["results"][0]["id"], second.data["results"][0]["id"])

    def test_validation_errors(self):
        self.assertEqual(self.get(principal(), limit=0).status_code, 400)
        self.assertEqual(self.get(principal(), date_from="05/12/2026").status_code, 400)
        self.assertEqual(self.get(principal(), date_from="2026-12-06", date_to="2026-12-01").status_code, 400)
        self.assertEqual(self.get(principal(), actor_id="-3").status_code, 400)


@override_settings(AUDIT_SERVICE_NAME="sales")
class AuditMiddlewareTests(TestCase):
    def setUp(self):
        self.factory = RequestFactory()

    def run_middleware(self, request, status=201):
        middleware = AuditOutboxMiddleware(lambda req: Response(status=status))
        return middleware(request)

    def test_authenticated_mutation_is_enqueued(self):
        request = self.factory.post("/api/sales/orders/", HTTP_X_REQUEST_ID="abc", HTTP_X_REAL_IP="192.168.1.4")
        request.user = principal()
        self.run_middleware(request)
        event = OutboxEvent.objects.get()
        self.assertEqual(event.event_type, audit_event_type("sales"))
        self.assertEqual(event.payload["company_id"], 10)
        self.assertEqual(event.payload["request_id"], "abc")
        self.assertEqual(event.payload["ip_address"], "192.168.1.4")
        self.assertEqual(event.payload["resource"], "api/sales/orders")

    def test_reads_anonymous_and_internal_calls_are_ignored(self):
        get = self.factory.get("/api/sales/orders/")
        get.user = principal()
        anonymous = self.factory.post("/api/sales/orders/")
        anonymous.user = SimpleNamespace(is_authenticated=False)
        internal = self.factory.post("/api/inventory/internal/stock-out/")
        internal.user = principal()
        for request in (get, anonymous, internal):
            self.run_middleware(request)
        self.assertFalse(OutboxEvent.objects.exists())

    def test_payload_builder_requires_company(self):
        request = self.factory.post("/api/sales/orders/")
        request.user = principal(company_id=None)
        self.assertIsNone(build_audit_payload(request, Response(status=201), "sales"))
