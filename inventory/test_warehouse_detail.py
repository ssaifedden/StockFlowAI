from types import SimpleNamespace
from unittest.mock import patch

from rest_framework import status
from rest_framework.test import APITestCase

from .models import Warehouse


class WarehouseDetailAPITests(APITestCase):
    databases = {"default", "inventory"}

    def setUp(self):
        self.user = SimpleNamespace(
            id=1,
            pk=1,
            company_id=1,
            is_authenticated=True,
        )
        self.client.force_authenticate(user=self.user)
        self.permission_patcher = patch(
            "accounts.permissions.HasRolePermission.has_permission",
            return_value=True,
        )
        self.permission_patcher.start()
        self.addCleanup(self.permission_patcher.stop)

        self.warehouse = Warehouse.objects.using("inventory").create(
            company_id=1,
            name="Main Warehouse",
            address="Settat",
            is_default=True,
            is_active=True,
        )
        self.url = f"/api/inventory/warehouses/{self.warehouse.pk}/"

    def test_retrieve_warehouse_in_own_company(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["name"], "Main Warehouse")

    def test_update_warehouse_in_own_company(self):
        response = self.client.patch(
            self.url,
            {"name": "Updated Warehouse"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.warehouse.refresh_from_db(using="inventory")
        self.assertEqual(self.warehouse.name, "Updated Warehouse")

    def test_delete_deactivates_warehouse_and_preserves_record(self):
        response = self.client.delete(self.url)

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.warehouse.refresh_from_db(using="inventory")
        self.assertFalse(self.warehouse.is_active)
        self.assertTrue(
            Warehouse.objects.using("inventory").filter(
                pk=self.warehouse.pk
            ).exists()
        )

    def test_cannot_retrieve_another_company_warehouse(self):
        other_warehouse = Warehouse.objects.using("inventory").create(
            company_id=2,
            name="Other Company Warehouse",
            is_active=True,
        )

        response = self.client.get(
            f"/api/inventory/warehouses/{other_warehouse.pk}/"
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_deactivated_warehouse_is_not_retrievable(self):
        self.warehouse.is_active = False
        self.warehouse.save(using="inventory", update_fields=["is_active"])

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
