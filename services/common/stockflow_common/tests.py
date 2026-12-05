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
