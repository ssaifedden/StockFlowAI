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
