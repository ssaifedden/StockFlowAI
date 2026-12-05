from types import SimpleNamespace

from rest_framework import status
from rest_framework.test import APITestCase

from .models import Customer, Supplier


class CRMCompanyOwnershipAPITests(APITestCase):
    databases = {"default", "crm"}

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

    def test_customer_create_ignores_client_supplied_company_id(self):
        response = self.client.post(
            "/api/crm/customers/",
            {
                "company_id": 2,
                "name": "Tenant-owned customer",
                "email": "tenant-customer@example.com",
                "credit_limit": "100.00",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        customer = Customer.objects.using("crm").get(pk=response.data["id"])
        self.assertEqual(customer.company_id, 1)

    def test_supplier_create_ignores_client_supplied_company_id(self):
        response = self.client.post(
            "/api/crm/suppliers/",
            {
                "company_id": 2,
                "name": "Tenant-owned supplier",
                "email": "tenant-supplier@example.com",
                "lead_time_days": 4,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        supplier = Supplier.objects.using("crm").get(pk=response.data["id"])
        self.assertEqual(supplier.company_id, 1)
