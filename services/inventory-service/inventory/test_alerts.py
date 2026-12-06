from decimal import Decimal

from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from inventory.models import StockBalance, Warehouse
from stockflow_common.authentication import Principal


def client_for(company_id, permissions=("VIEW_STOCK",)):
    client = APIClient()
    client.force_authenticate(user=Principal(5, company_id, "u@example.test", "U", ("MANAGER",), frozenset(permissions)))
    return client


class InventoryAlertTests(TestCase):
    """GET /api/inventory/alerts/: balances at or below their minimum (docs/ALERTS_API.md)."""

    def setUp(self):
        self.main = Warehouse.objects.create(company_id=1, name="Main", is_default=True)
        self.closed = Warehouse.objects.create(company_id=1, name="Closed", is_active=False)
        other = Warehouse.objects.create(company_id=2, name="Other", is_default=True)

        def balance(warehouse, product_id, quantity, minimum):
            return StockBalance.objects.create(
                company_id=warehouse.company_id, warehouse=warehouse, product_id=product_id,
                quantity=Decimal(quantity), minimum_stock=Decimal(minimum),
            )

        self.out = balance(self.main, 1, "0", "5")
        self.low = balance(self.main, 2, "3", "5")
        balance(self.main, 3, "9", "5")          # above minimum
        balance(self.main, 4, "0", "0")          # minimum 0: not tracked
        balance(self.closed, 5, "0", "5")        # inactive warehouse
        balance(other, 6, "0", "5")              # other company

    def test_out_of_stock_first_then_low_stock(self):
        response = client_for(1).get("/api/inventory/alerts/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["service"], "inventory")
        self.assertEqual(response.data["count"], 2)
        first, second = response.data["alerts"]
        self.assertEqual((first["type"], first["severity"], first["id"]), ("OUT_OF_STOCK", "HIGH", f"stock-{self.out.pk}"))
        self.assertEqual((second["type"], second["severity"]), ("LOW_STOCK", "MEDIUM"))
        self.assertEqual(second["data"]["product_id"], 2)
        self.assertEqual(second["data"]["warehouse_name"], "Main")
        self.assertEqual(second["link"], "/inventory")

    def test_needs_view_stock(self):
        self.assertEqual(client_for(1, ()).get("/api/inventory/alerts/").status_code, 403)
        self.assertEqual(APIClient().get("/api/inventory/alerts/").status_code, 401)

    @override_settings(SERVICE_SHARED_SECRET="digest-secret", AUTH_SERVICE_SHARED_SECRET="digest-secret")
    def test_internal_route_needs_service_token_and_company(self):
        url = "/api/inventory/internal/alerts/"
        self.assertEqual(APIClient().get(url, {"company_id": 1}).status_code, 403)
        self.assertEqual(APIClient().get(url, {"company_id": 1}, HTTP_X_SERVICE_TOKEN="wrong").status_code, 403)
        self.assertEqual(APIClient().get(url, HTTP_X_SERVICE_TOKEN="digest-secret").status_code, 400)
        response = APIClient().get(url, {"company_id": 2}, HTTP_X_SERVICE_TOKEN="digest-secret")
        self.assertEqual(response.status_code, 200)
        self.assertEqual([alert["data"]["product_id"] for alert in response.data["alerts"]], [6])
