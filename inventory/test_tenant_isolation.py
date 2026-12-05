from decimal import Decimal
from types import SimpleNamespace

from rest_framework import status
from rest_framework.test import APITestCase

from .models import Warehouse, StockBalance, StockMovement


class InventoryTenantConsistencyAPITests(APITestCase):
    databases = {"inventory"}

    def setUp(self):
        user = SimpleNamespace(
            id=10,
            pk=10,
            company_id=1,
            is_authenticated=True,
        )
        self.client.force_authenticate(user=user)
        from unittest.mock import patch
        patcher = patch(
            "accounts.permissions.HasRolePermission.has_permission",
            return_value=True,
        )
        patcher.start()
        self.addCleanup(patcher.stop)

        self.own_warehouse = Warehouse.objects.using("inventory").create(
            company_id=1,
            name="Company 1 Warehouse",
            is_active=True,
        )
        self.foreign_warehouse = Warehouse.objects.using("inventory").create(
            company_id=2,
            name="Company 2 Warehouse",
            is_active=True,
        )

        StockBalance.objects.using("inventory").create(
            company_id=1,
            warehouse=self.own_warehouse,
            product_id=101,
            quantity=Decimal("5.000"),
        )
        # Simulates inconsistent legacy data: the row says company 1,
        # but its warehouse belongs to company 2.
        StockBalance.objects.using("inventory").create(
            company_id=1,
            warehouse=self.foreign_warehouse,
            product_id=202,
            quantity=Decimal("9.000"),
        )

        StockMovement.objects.using("inventory").create(
            company_id=1,
            warehouse=self.own_warehouse,
            product_id=101,
            movement_type=StockMovement.MovementType.IN,
            quantity=Decimal("5.000"),
            quantity_before=Decimal("0.000"),
            quantity_after=Decimal("5.000"),
        )
        StockMovement.objects.using("inventory").create(
            company_id=1,
            warehouse=self.foreign_warehouse,
            product_id=202,
            movement_type=StockMovement.MovementType.IN,
            quantity=Decimal("9.000"),
            quantity_before=Decimal("0.000"),
            quantity_after=Decimal("9.000"),
        )

    def test_stock_balance_list_excludes_rows_with_foreign_company_warehouse(self):
        response = self.client.get("/api/inventory/stock-balances/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["product_id"], 101)

    def test_stock_movement_list_excludes_rows_with_foreign_company_warehouse(self):
        response = self.client.get("/api/inventory/stock-movements/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["product_id"], 101)
