from types import SimpleNamespace
from unittest.mock import patch

from django.http import HttpResponse
from django.test import RequestFactory, TestCase
from rest_framework.test import APITestCase

from .middleware import AuditLogMiddleware
from .models import AuditEvent


class AuditLogMiddlewareTests(TestCase):
    databases = {"default"}

    def test_authenticated_api_mutation_is_recorded_without_body_data(self):
        request = RequestFactory().post(
            "/api/inventory/stock-in/",
            {"secret": "must-not-be-stored"},
            HTTP_X_REQUEST_ID="req-test-123",
            HTTP_USER_AGENT="StockFlow test",
        )
        request.user = SimpleNamespace(
            is_authenticated=True, company_id=7, pk=42
        )
        middleware = AuditLogMiddleware(lambda req: HttpResponse(status=201))
        response = middleware(request)

        self.assertEqual(response.status_code, 201)
        event = AuditEvent.objects.get()
        self.assertEqual(event.company_id, 7)
        self.assertEqual(event.actor_id, 42)
        self.assertEqual(event.method, "POST")
        self.assertEqual(event.status_code, 201)
        self.assertEqual(event.request_id, "req-test-123")
        self.assertNotIn("secret", event.metadata)

    def test_untrusted_forwarded_ip_is_not_used_and_invalid_remote_ip_is_ignored(self):
        request = RequestFactory().post(
            "/api/inventory/stock-in/",
            HTTP_X_FORWARDED_FOR="203.0.113.9",
            REMOTE_ADDR="not-an-ip",
        )
        request.user = SimpleNamespace(is_authenticated=True, company_id=7, pk=42)
        AuditLogMiddleware(lambda req: HttpResponse(status=201))(request)
        event = AuditEvent.objects.get()
        self.assertIsNone(event.ip_address)

    def test_read_and_unauthenticated_requests_are_not_recorded(self):
        request = RequestFactory().get("/api/inventory/stock-balances/")
        request.user = SimpleNamespace(is_authenticated=True, company_id=7, pk=42)
        AuditLogMiddleware(lambda req: HttpResponse(status=200))(request)

        request = RequestFactory().post("/api/inventory/stock-in/")
        request.user = SimpleNamespace(is_authenticated=False)
        AuditLogMiddleware(lambda req: HttpResponse(status=401))(request)

        self.assertEqual(AuditEvent.objects.count(), 0)


class AuditEventAPITests(APITestCase):
    databases = {"default"}

    def setUp(self):
        self.user = SimpleNamespace(
            id=1, pk=1, company_id=1, is_authenticated=True
        )
        self.client.force_authenticate(user=self.user)
        patcher = patch(
            "accounts.permissions.HasRolePermission.has_permission",
            return_value=True,
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        AuditEvent.objects.create(
            company_id=1, actor_id=1, action="API.POST api/inventory/stock-in",
            resource="api/inventory/stock-in", method="POST",
            path="/api/inventory/stock-in/", status_code=201,
        )
        AuditEvent.objects.create(
            company_id=2, actor_id=2, action="API.POST api/inventory/stock-in",
            resource="api/inventory/stock-in", method="POST",
            path="/api/inventory/stock-in/", status_code=201,
        )

    def test_list_is_company_scoped(self):
        response = self.client.get("/api/audit/events/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["company_id"], 1)

    def test_rejects_invalid_limit_and_actor_id(self):
        response = self.client.get("/api/audit/events/?limit=500")
        self.assertEqual(response.status_code, 400)
        response = self.client.get("/api/audit/events/?actor_id=abc")
        self.assertEqual(response.status_code, 400)
