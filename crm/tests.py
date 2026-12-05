from types import SimpleNamespace

from rest_framework.test import APITestCase, APIClient
from rest_framework import status


from .models import Customer, Supplier


class CRMAPITests(APITestCase):

    databases = {'default', 'crm'}

    def setUp(self):
        self.user = SimpleNamespace(
            id=1,
            pk=1,
            company_id=1,
            is_authenticated=True
        )

        self.client.force_authenticate(user=self.user)
        from unittest.mock import patch
        patcher = patch(
            "accounts.permissions.HasRolePermission.has_permission",
            return_value=True,
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    # 1. Test Customer Creation
    def test_create_customer(self):
        data = {
            'name': 'Test Customer',
            'email': 'customer@test.com',
            'credit_limit': '10000.00'
        }

        response = self.client.post(
            '/api/crm/customers/',
            data,
            format='json'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED
        )

    # 2. Test Supplier Creation
    def test_create_supplier(self):
        data = {
            'name': 'Test Supplier',
            'email': 'supplier@test.com',
            'lead_time_days': 7
        }

        response = self.client.post(
            '/api/crm/suppliers/',
            data,
            format='json'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED
        )

    # 3. Test Negative Customer Credit Limit
    def test_customer_negative_credit_limit(self):
        data = {
            'name': 'Invalid Customer',
            'email': 'invalid@test.com',
            'credit_limit': '-100.00'
        }

        response = self.client.post(
            '/api/crm/customers/',
            data,
            format='json'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST
        )

    # 4. Test Negative Supplier Lead Time
    def test_supplier_negative_lead_time(self):
        data = {
            'name': 'Invalid Supplier',
            'email': 'invalid@supplier.com',
            'lead_time_days': -5
        }

        response = self.client.post(
            '/api/crm/suppliers/',
            data,
            format='json'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST
        )

    # 5. Test Multi-company Isolation
    def test_customer_company_isolation(self):

        Customer.objects.create(
            company_id=1,
            name='Company 1 Customer',
            email='company1@test.com'
        )

        Customer.objects.create(
            company_id=2,
            name='Company 2 Customer',
            email='company2@test.com'
        )

        response = self.client.get(
            '/api/crm/customers/'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK
        )

        self.assertEqual(response.data['count'], 1)
        self.assertEqual(len(response.data['results']), 1)
        self.assertEqual(
            response.data['results'][0]['name'],'Company 1 Customer')

    # 6. Test Unauthenticated Access
    def test_unauthenticated_customer_access(self):

        unauthenticated_client = APIClient()

        response = unauthenticated_client.get(
            '/api/crm/customers/'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED
        )



    # 7. Test Customer Detail
    def test_customer_detail(self):

        customer = Customer.objects.create(
            company_id=1,
            name='Detail Customer',
            email='detail@test.com',
            credit_limit=5000
        )

        response = self.client.get(
            f'/api/crm/customers/{customer.id}/'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK
        )

        self.assertEqual(
            response.data['name'],
            'Detail Customer'
        )

    # 8. Test Customer Update
    def test_customer_update(self):

        customer = Customer.objects.create(
            company_id=1,
            name='Old Customer',
            email='old@test.com',
            credit_limit=1000
        )

        data = {
            'name': 'Updated Customer',
            'phone': '0612345678'
        }

        response = self.client.patch(
            f'/api/crm/customers/{customer.id}/',
            data,
            format='json'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK
        )

        self.assertEqual(
            response.data['name'],
            'Updated Customer'
        )

        self.assertEqual(
            response.data['phone'],
            '0612345678'
        )


    # 9. Test Supplier Detail
    def test_supplier_detail(self):

        supplier = Supplier.objects.create(
            company_id=1,
            name='Detail Supplier',
            email='detail@supplier.com',
            lead_time_days=5
        )

        response = self.client.get(
            f'/api/crm/suppliers/{supplier.id}/'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK
        )

        self.assertEqual(
            response.data['name'],
            'Detail Supplier'
        )

    # 10. Test Supplier Update
    def test_supplier_update(self):

        supplier = Supplier.objects.create(
            company_id=1,
            name='Old Supplier',
            email='old@supplier.com',
            lead_time_days=7
        )

        data = {
            'name': 'Updated Supplier',
            'lead_time_days': 10
        }

        response = self.client.patch(
            f'/api/crm/suppliers/{supplier.id}/',
            data,
            format='json'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK
        )

        self.assertEqual(
            response.data['name'],
            'Updated Supplier'
        )

        self.assertEqual(
            response.data['lead_time_days'],
            10
        )


    # 11. Test Customer Soft Delete
    def test_customer_soft_delete(self):

        customer = Customer.objects.create(
            company_id=1,
            name='Delete Customer',
            email='delete@test.com',
            credit_limit=1000
        )

        response = self.client.delete(
            f'/api/crm/customers/{customer.id}/'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_204_NO_CONTENT
        )

        # Verify customer is hidden from API
        response = self.client.get(
            f'/api/crm/customers/{customer.id}/'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND
        )

        # Verify customer still exists in database
        deleted_customer = Customer.objects.get(
            id=customer.id
        )

        self.assertFalse(deleted_customer.is_active)

    # 12. Test Supplier Soft Delete
    def test_supplier_soft_delete(self):

        supplier = Supplier.objects.create(
            company_id=1,
            name='Delete Supplier',
            email='delete@supplier.com',
            lead_time_days=5
        )

        response = self.client.delete(
            f'/api/crm/suppliers/{supplier.id}/'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_204_NO_CONTENT
        )

        # Verify supplier is hidden from API
        response = self.client.get(
            f'/api/crm/suppliers/{supplier.id}/'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND
        )

        # Verify supplier still exists in database
        deleted_supplier = Supplier.objects.get(
            id=supplier.id
        )

        self.assertFalse(deleted_supplier.is_active)



    # 13. Test Customer Detail Company Isolation
    def test_customer_detail_company_isolation(self):

        customer = Customer.objects.create(
            company_id=2,
            name='Private Customer',
            email='private@test.com'
        )

        response = self.client.get(
            f'/api/crm/customers/{customer.id}/'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND
        )

    # 14. Test Supplier Detail Company Isolation
    def test_supplier_detail_company_isolation(self):

        supplier = Supplier.objects.create(
            company_id=2,
            name='Private Supplier',
            email='private@supplier.com'
        )

        response = self.client.get(
            f'/api/crm/suppliers/{supplier.id}/'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND
        )

    # 15. Test Customer PATCH Company Isolation
    def test_customer_patch_company_isolation(self):

        customer = Customer.objects.create(
            company_id=2,
            name='Private Customer',
            email='private@test.com'
        )

        data = {
            'name': 'Hacked Customer'
        }

        response = self.client.patch(
            f'/api/crm/customers/{customer.id}/',
            data,
            format='json'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND
        )

        customer.refresh_from_db()

        self.assertEqual(
            customer.name,
            'Private Customer'
        )


    # 16. Test Supplier PATCH Company Isolation
    def test_supplier_patch_company_isolation(self):

        supplier = Supplier.objects.create(
            company_id=2,
            name='Private Supplier',
            email='private@supplier.com'
        )

        data = {
            'name': 'Hacked Supplier'
        }

        response = self.client.patch(
            f'/api/crm/suppliers/{supplier.id}/',
            data,
            format='json'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND
        )

        supplier.refresh_from_db()

        self.assertEqual(
            supplier.name,
            'Private Supplier'
        )


    # 17. Test Customer DELETE Company Isolation
    def test_customer_delete_company_isolation(self):

        customer = Customer.objects.create(
            company_id=2,
            name='Private Customer',
            email='private@test.com'
        )

        response = self.client.delete(
            f'/api/crm/customers/{customer.id}/'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND
        )

        customer.refresh_from_db()

        self.assertTrue(customer.is_active)


    # 18. Test Supplier DELETE Company Isolation
    def test_supplier_delete_company_isolation(self):

        supplier = Supplier.objects.create(
            company_id=2,
            name='Private Supplier',
            email='private@supplier.com'
        )

        response = self.client.delete(
            f'/api/crm/suppliers/{supplier.id}/'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND
        )

        supplier.refresh_from_db()

        self.assertTrue(supplier.is_active)

    # Tenant ownership must come from the authenticated user, not request data.
    def test_customer_creation_ignores_spoofed_company_id(self):
        response = self.client.post(
            "/api/crm/customers/",
            {
                "name": "Tenant Safe Customer",
                "email": "tenant-safe-customer@test.com",
                "credit_limit": "250.00",
                "company_id": 999,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["company_id"], 1)
        customer = Customer.objects.get(pk=response.data["id"])
        self.assertEqual(customer.company_id, 1)

    def test_supplier_creation_ignores_spoofed_company_id(self):
        response = self.client.post(
            "/api/crm/suppliers/",
            {
                "name": "Tenant Safe Supplier",
                "email": "tenant-safe-supplier@test.com",
                "lead_time_days": 4,
                "company_id": 999,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["company_id"], 1)
        supplier = Supplier.objects.get(pk=response.data["id"])
        self.assertEqual(supplier.company_id, 1)

    def test_create_customer_and_supplier_cannot_spoof_company_id(self):
        customer_response = self.client.post(
            "/api/crm/customers/",
            {
                "name": "Spoofed Customer",
                "email": "spoofed-customer@example.com",
                "credit_limit": "0.00",
                "company_id": 2,
            },
            format="json",
        )
        supplier_response = self.client.post(
            "/api/crm/suppliers/",
            {
                "name": "Spoofed Supplier",
                "email": "spoofed-supplier@example.com",
                "lead_time_days": 0,
                "company_id": 2,
            },
            format="json",
        )

        self.assertEqual(customer_response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(supplier_response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(customer_response.data["company_id"], 1)
        self.assertEqual(supplier_response.data["company_id"], 1)
        self.assertFalse(Customer.objects.using("crm").filter(
            company_id=2, email="spoofed-customer@example.com"
        ).exists())
        self.assertFalse(Supplier.objects.using("crm").filter(
            company_id=2, email="spoofed-supplier@example.com"
        ).exists())
