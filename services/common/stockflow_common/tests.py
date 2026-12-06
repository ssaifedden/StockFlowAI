from unittest.mock import patch

from django.test import SimpleTestCase, TestCase
from rest_framework.test import APIClient

from .openapi import hide_internal_endpoints


class ReadinessTests(TestCase):
    def test_ready_when_database_answers(self):
        response = APIClient().get(self._url())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["checks"]["database"], "ok")

    def test_503_when_database_fails(self):
        with patch("stockflow_common.health.connections") as connections:
            connections.__getitem__.return_value.cursor.side_effect = RuntimeError("down")
            response = APIClient().get(self._url())
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.data["status"], "unavailable")

    def test_schema_is_public_and_excludes_internal_routes(self):
        response = APIClient().get(self._url("schema"), {"format": "json"})
        self.assertEqual(response.status_code, 200)
        paths = response.json()["paths"]
        self.assertTrue(paths)
        self.assertFalse([path for path in paths if "/internal/" in path or not path.startswith("/api/")])

    @staticmethod
    def _url(name="health"):
        from django.urls import reverse

        return reverse("readiness" if name == "health" else "openapi-schema")


class SchemaHookTests(SimpleTestCase):
    def test_hook_keeps_only_public_api(self):
        endpoints = [("/api/x/items/",), ("/api/x/internal/sync/",), ("/health/",)]
        self.assertEqual(hide_internal_endpoints(endpoints), [("/api/x/items/",)])


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self):
        import json

        return json.dumps(self.payload).encode()


ACTIVE = {
    "active": True,
    "user": {"id": 5, "company_id": 9, "email": "a@example.test", "full_name": "A", "roles": ["MANAGER"],
             "permissions": ["VIEW_STOCK"]},
}


class AuthServiceAuthenticationTests(SimpleTestCase):
    """Token introspection through Auth Service, with the short in-memory cache."""

    def setUp(self):
        from .authentication import introspection_cache

        introspection_cache.clear()
        self.addCleanup(introspection_cache.clear)

    def _authenticate(self, header="Token abc"):
        from rest_framework.test import APIRequestFactory

        from .authentication import AuthServiceAuthentication

        request = APIRequestFactory().get("/", HTTP_AUTHORIZATION=header)
        return AuthServiceAuthentication().authenticate(request)

    def test_principal_carries_company_roles_and_permissions(self):
        with self.settings(AUTH_SERVICE_URL="http://auth.test", AUTH_SERVICE_SHARED_SECRET="s"), patch(
            "urllib.request.urlopen", return_value=FakeResponse(ACTIVE)
        ):
            user, auth = self._authenticate()
        self.assertEqual((user.id, user.company_id, user.roles), (5, 9, ("MANAGER",)))
        self.assertEqual(user.permissions, frozenset({"VIEW_STOCK"}))
        self.assertEqual(auth, {"token": "abc"})

    def test_second_request_uses_cache(self):
        with self.settings(AUTH_SERVICE_URL="http://auth.test", AUTH_SERVICE_SHARED_SECRET="s", AUTH_INTROSPECTION_CACHE_SECONDS=30), patch(
            "urllib.request.urlopen", return_value=FakeResponse(ACTIVE)
        ) as urlopen:
            first, _ = self._authenticate()
            second, _ = self._authenticate()
            self._authenticate("Token other")
        self.assertEqual(first, second)
        self.assertEqual(urlopen.call_count, 2)  # "abc" once, "other" once

    def test_cache_expires(self):
        from . import authentication

        with self.settings(AUTH_SERVICE_URL="http://auth.test", AUTH_SERVICE_SHARED_SECRET="s", AUTH_INTROSPECTION_CACHE_SECONDS=30), patch(
            "urllib.request.urlopen", return_value=FakeResponse(ACTIVE)
        ) as urlopen, patch.object(authentication, "time") as clock:
            clock.monotonic.side_effect = [100.0, 131.0, 131.0]  # put, expired get, put again
            self._authenticate()
            self._authenticate()
        self.assertEqual(urlopen.call_count, 2)

    def test_cache_can_be_disabled(self):
        with self.settings(AUTH_SERVICE_URL="http://auth.test", AUTH_SERVICE_SHARED_SECRET="s", AUTH_INTROSPECTION_CACHE_SECONDS=0), patch(
            "urllib.request.urlopen", return_value=FakeResponse(ACTIVE)
        ) as urlopen:
            self._authenticate()
            self._authenticate()
        self.assertEqual(urlopen.call_count, 2)

    def test_inactive_token_is_rejected_and_not_cached(self):
        from rest_framework.exceptions import AuthenticationFailed

        with self.settings(AUTH_SERVICE_URL="http://auth.test", AUTH_SERVICE_SHARED_SECRET="s"), patch(
            "urllib.request.urlopen", return_value=FakeResponse({"active": False})
        ) as urlopen:
            for _ in range(2):
                with self.assertRaisesMessage(AuthenticationFailed, "Invalid or inactive token."):
                    self._authenticate()
        self.assertEqual(urlopen.call_count, 2)

    def test_auth_down_gives_503(self):
        import urllib.error

        from .authentication import AuthServiceUnavailable

        with self.settings(AUTH_SERVICE_URL="http://auth.test", AUTH_SERVICE_SHARED_SECRET="s"), patch(
            "urllib.request.urlopen", side_effect=urllib.error.URLError("down")
        ):
            with self.assertRaises(AuthServiceUnavailable):
                self._authenticate()

    def test_no_header_means_anonymous_and_bad_header_is_rejected(self):
        from rest_framework.exceptions import AuthenticationFailed

        from rest_framework.test import APIRequestFactory

        from .authentication import AuthServiceAuthentication

        self.assertIsNone(AuthServiceAuthentication().authenticate(APIRequestFactory().get("/")))
        with self.assertRaises(AuthenticationFailed):
            self._authenticate("Bearer abc")

    def test_cached_tokens_are_bounded_and_hashed(self):
        from . import authentication

        cache = authentication._IntrospectionCache()
        with patch.object(authentication, "MAX_CACHED_TOKENS", 3):
            for index in range(5):
                cache.put(f"token-{index}", index, 30)
        self.assertEqual(len(cache), 3)
        self.assertIsNone(cache.get("token-0"))
        self.assertEqual(cache.get("token-4"), 4)
        self.assertNotIn("token-4", "".join(cache._entries))


class HasRequiredPermissionTests(SimpleTestCase):
    def _check(self, permissions, required, method="get", mixin=False):
        from types import SimpleNamespace

        from rest_framework.test import APIRequestFactory

        from .authentication import Principal
        from .permissions import HasRequiredPermission, RolePermissionRequiredMixin

        user = Principal(1, 1, "u@example.test", "U", (), frozenset(permissions))
        request = SimpleNamespace(user=user, method=method.upper())
        if mixin:
            view = RolePermissionRequiredMixin()
            view.permission_map = {"read": "VIEW_STOCK", "write": "MANAGE_STOCK"}
            view.request = request
            return all(p.has_permission(request, view) for p in view.get_permissions())
        return HasRequiredPermission().has_permission(request, SimpleNamespace(required_permission=required))

    def test_required_code_must_be_granted(self):
        self.assertTrue(self._check({"VIEW_STOCK"}, "VIEW_STOCK"))
        self.assertFalse(self._check({"VIEW_STOCK"}, "MANAGE_STOCK"))

    def test_view_without_code_is_denied(self):
        self.assertFalse(self._check({"VIEW_STOCK"}, None))

    def test_mixin_uses_read_code_for_get_and_write_code_otherwise(self):
        self.assertTrue(self._check({"VIEW_STOCK"}, None, "get", mixin=True))
        self.assertFalse(self._check({"VIEW_STOCK"}, None, "post", mixin=True))
        self.assertTrue(self._check({"MANAGE_STOCK"}, None, "post", mixin=True))

# --- Prometheus metrics (stockflow_common.metrics) ---------------------------
# Tests run without PROMETHEUS_MULTIPROC_DIR (only gunicorn sets it), so the
# counters live in this process and never touch a running service's files.

from django.http import HttpResponse as _HttpResponse  # noqa: E402
from django.test import override_settings  # noqa: E402
from django.urls import path as _path  # noqa: E402


def _item_view(request, pk):
    return _HttpResponse("ok")


# Tiny URLconf used by PrometheusMiddlewareTests through ROOT_URLCONF.
urlpatterns = [_path("items/<int:pk>/", _item_view)]


def _requests_total(route, status):
    from prometheus_client import REGISTRY

    from .metrics import service_name

    labels = {"service": service_name(), "method": "GET", "route": route, "status": status}
    return REGISTRY.get_sample_value("stockflow_http_requests_total", labels) or 0


@override_settings(ROOT_URLCONF="stockflow_common.tests")
class PrometheusMiddlewareTests(TestCase):
    def test_request_is_counted_under_its_url_pattern(self):
        before = _requests_total("items/<int:pk>/", "200")
        self.assertEqual(self.client.get("/items/42/").status_code, 200)
        self.assertEqual(_requests_total("items/<int:pk>/", "200"), before + 1)
        self.assertEqual(_requests_total("items/42/", "200"), 0)  # never the raw path

    def test_unknown_paths_share_one_label(self):
        from .metrics import UNMATCHED_ROUTE

        before = _requests_total(UNMATCHED_ROUTE, "404")
        self.client.get("/no-such-page-1/")
        self.client.get("/no-such-page-2/")
        self.assertEqual(_requests_total(UNMATCHED_ROUTE, "404"), before + 2)


class MetricsEndpointTests(TestCase):
    def test_metrics_endpoint_exposes_http_and_eventing_metrics(self):
        from django.apps import apps
        from django.urls import reverse

        self.client.get(reverse("readiness"))
        response = self.client.get(reverse("prometheus-metrics"))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response["Content-Type"].startswith("text/plain"))
        body = response.content.decode()
        self.assertIn("stockflow_http_requests_total{", body)
        self.assertIn("stockflow_http_request_duration_seconds_bucket{", body)
        if apps.is_installed("eventing"):
            self.assertIn("stockflow_outbox_backlog{", body)
            self.assertIn('status="FAILED"', body)

    def test_metrics_endpoint_is_not_in_the_openapi_schema(self):
        from django.urls import reverse

        paths = self.client.get(reverse("openapi-schema"), {"format": "json"}).json()["paths"]
        self.assertFalse([p for p in paths if "metrics" in p])


class EventingStateCollectorTests(TestCase):
    @staticmethod
    def _samples():
        from .metrics import EventingStateCollector

        return {
            (sample.name, sample.labels.get("status")): sample.value
            for family in EventingStateCollector().collect()
            for sample in family.samples
        }

    def test_nothing_reported_when_eventing_is_not_installed(self):
        from .metrics import render_metrics

        with patch("stockflow_common.metrics.apps.is_installed", return_value=False):
            self.assertEqual(self._samples(), {})
            self.assertIn(b"stockflow_http_request", render_metrics())

    def test_database_error_does_not_break_the_scrape(self):
        with patch("stockflow_common.metrics.apps.is_installed", return_value=True), patch(
            "stockflow_common.metrics.EventingStateCollector._outbox", side_effect=RuntimeError("db down")
        ), self.assertLogs("stockflow_common.metrics", "ERROR"):
            self.assertEqual(self._samples(), {})

    def test_backlog_and_saga_counts(self):
        from django.apps import apps

        if not apps.is_installed("eventing"):
            self.skipTest("eventing is not installed in this service")
        from eventing.models import OutboxEvent, SagaExecution, enqueue_event

        OutboxEvent.objects.all().delete()
        enqueue_event(aggregate_type="test", aggregate_id=1, event_type="test.created", payload={})
        SagaExecution.objects.create(
            saga_type="test", aggregate_type="test", aggregate_id="1", company_id=1,
            idempotency_key="metrics-test-1", status=SagaExecution.Status.FAILED,
        )
        samples = self._samples()
        self.assertEqual(samples[("stockflow_outbox_backlog", None)], 1)
        self.assertGreaterEqual(samples[("stockflow_outbox_oldest_age_seconds", None)], 0)
        self.assertEqual(samples[("stockflow_saga_executions", "FAILED")], 1)
        self.assertEqual(samples[("stockflow_saga_executions", "COMPLETED")], 0)
