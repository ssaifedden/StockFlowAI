from django.test import SimpleTestCase
from rest_framework.test import APIClient


class ServiceHealthTests(SimpleTestCase):
    def test_health_endpoint_is_public_and_identifies_service(self):
        response = APIClient().get("/health/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["service"], "auth-service")
        self.assertEqual(response.data["status"], "ok")

    def test_health_endpoint_is_not_limited_by_anonymous_api_throttle(self):
        client = APIClient()

        # The default anonymous API quota is 30/hour. Health probes must not
        # consume or be blocked by that quota.
        for _ in range(35):
            response = client.get("/health/")
            self.assertEqual(response.status_code, 200)
