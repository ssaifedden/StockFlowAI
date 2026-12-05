from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase


class HealthCheckTests(SimpleTestCase):
    def test_liveness_returns_ok_without_database_access(self):
        response = self.client.get("/api/health/live/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    @patch("healthcheck.views.connections")
    def test_readiness_checks_all_database_aliases(self, connections):
        connection = MagicMock()
        cursor = connection.cursor.return_value.__enter__.return_value
        cursor.fetchone.return_value = (1,)
        connections.__getitem__.return_value = connection

        response = self.client.get("/api/health/ready/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")
        self.assertEqual(
            set(response.json()["databases"]),
            {"default", "catalog", "inventory", "crm", "sales", "purchases"},
        )
        self.assertEqual(connections.__getitem__.call_count, 6)

    @patch("healthcheck.views.connections")
    def test_readiness_returns_503_when_a_database_is_unavailable(self, connections):
        healthy_connection = MagicMock()
        healthy_connection.cursor.return_value.__enter__.return_value.fetchone.return_value = (1,)

        def get_connection(alias):
            if alias == "inventory":
                raise Exception("database unavailable")
            return healthy_connection

        connections.__getitem__.side_effect = get_connection

        response = self.client.get("/api/health/ready/")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["status"], "degraded")
        self.assertEqual(response.json()["databases"]["inventory"], "unavailable")
        self.assertEqual(len(response.json()["databases"]), 6)
