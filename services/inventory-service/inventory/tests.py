from django.test import SimpleTestCase
from rest_framework.test import APIClient


class ServiceHealthTests(SimpleTestCase):
    def test_health_endpoint_is_public_and_identifies_service(self):
        response = APIClient().get("/health/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["service"], "inventory-service")
        self.assertEqual(response.data["status"], "ok")
