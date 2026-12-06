from decimal import Decimal
from unittest.mock import patch

from django.test import SimpleTestCase, TestCase
from rest_framework.test import APIClient

from inventory.models import StockBalance, StockMovement, Warehouse
from inventory.services import stock_out_many


class ServiceHealthTests(SimpleTestCase):
    def test_health_endpoint_is_public_and_identifies_service(self):
        response = APIClient().get("/health/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["service"], "inventory-service")
        self.assertEqual(response.data["status"], "ok")


class StockOutManyTests(TestCase):
    """Sales confirmation deducts stock through stock_out_many (regression:
    a leftover monolith database alias made every call fail with HTTP 500)."""

    def setUp(self):
        self.warehouse = Warehouse.objects.create(company_id=1, name="Main", is_default=True)
        StockBalance.objects.create(company_id=1, warehouse=self.warehouse, product_id=7, quantity=Decimal("10"))

    @patch("inventory.services.validate_product_belongs_to_company")
    def test_deducts_balances_and_records_movements_once(self, _validate):
        args = dict(company_id=1, warehouse_id=self.warehouse.pk,
                    items=[{"product_id": 7, "quantity": "4.000"}], idempotency_key="sale-1")
        operation, movements, created = stock_out_many(**args)
        self.assertTrue(created)
        self.assertEqual(len(movements), 1)
        self.assertEqual(StockBalance.objects.get(product_id=7).quantity, Decimal("6"))

        _op, _movements, created_again = stock_out_many(**args)
        self.assertFalse(created_again)
        self.assertEqual(StockBalance.objects.get(product_id=7).quantity, Decimal("6"))
        self.assertEqual(StockMovement.objects.filter(operation=operation).count(), 1)
