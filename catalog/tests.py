from django.test import TestCase

from .models import Category, Product
from .views import ProductDetailView


class ProductSoftDeletionTests(TestCase):
    databases = {"catalog"}

    def setUp(self):
        self.category = Category.objects.using("catalog").create(
            company_id=1,
            name="Hardware",
        )
        self.product = Product.objects.using("catalog").create(
            company_id=1,
            category=self.category,
            name="Test product",
            sku="TEST-001",
            purchase_price="10.00",
            selling_price="15.00",
            unit="unit",
        )

    def test_destroy_deactivates_product_and_preserves_its_record(self):
        view = ProductDetailView()

        view.perform_destroy(self.product)

        self.product.refresh_from_db(using="catalog")
        self.assertFalse(self.product.is_active)
        self.assertTrue(
            Product.objects.using("catalog").filter(
                pk=self.product.pk,
                company_id=1,
            ).exists()
        )


from types import SimpleNamespace
from unittest.mock import patch

from rest_framework import status
from rest_framework.test import APITestCase


class CatalogTenantIsolationAPITests(APITestCase):
    databases = {"default", "catalog"}

    def setUp(self):
        self.user = SimpleNamespace(
            id=101,
            pk=101,
            company_id=1,
            is_authenticated=True,
        )
        self.client.force_authenticate(user=self.user)
        permission_patcher = patch(
            "accounts.permissions.HasRolePermission.has_permission",
            return_value=True,
        )
        permission_patcher.start()
        self.addCleanup(permission_patcher.stop)

        self.own_category = Category.objects.using("catalog").create(
            company_id=1,
            name="Company One Category",
        )
        self.other_category = Category.objects.using("catalog").create(
            company_id=2,
            name="Company Two Category",
        )
        self.own_product = Product.objects.using("catalog").create(
            company_id=1,
            category=self.own_category,
            name="Company One Product",
            sku="CO1-001",
            purchase_price="10.00",
            selling_price="15.00",
        )
        self.other_product = Product.objects.using("catalog").create(
            company_id=2,
            category=self.other_category,
            name="Company Two Product",
            sku="CO2-001",
            purchase_price="20.00",
            selling_price="25.00",
        )

    def test_product_list_only_returns_current_company_products(self):
        response = self.client.get("/api/catalog/products/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            [item["id"] for item in response.data],
            [self.own_product.id],
        )

    def test_other_company_product_detail_is_hidden(self):
        response = self.client.get(
            f"/api/catalog/products/{self.other_product.id}/"
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_other_company_product_cannot_be_updated_or_deleted(self):
        patch_response = self.client.patch(
            f"/api/catalog/products/{self.other_product.id}/",
            {"name": "Tampered Product"},
            format="json",
        )
        delete_response = self.client.delete(
            f"/api/catalog/products/{self.other_product.id}/"
        )

        self.assertEqual(
            patch_response.status_code,
            status.HTTP_404_NOT_FOUND,
        )
        self.assertEqual(
            delete_response.status_code,
            status.HTTP_404_NOT_FOUND,
        )
        self.other_product.refresh_from_db(using="catalog")
        self.assertEqual(self.other_product.name, "Company Two Product")
        self.assertTrue(self.other_product.is_active)

    def test_product_cannot_reference_another_company_category(self):
        response = self.client.post(
            "/api/catalog/products/",
            {
                "category": self.other_category.id,
                "name": "Invalid Cross Company Product",
                "sku": "CROSS-001",
                "purchase_price": "5.00",
                "selling_price": "8.00",
                "unit": "unit",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(
            Product.objects.using("catalog").filter(
                company_id=1,
                sku="CROSS-001",
            ).exists()
        )


    def test_product_cannot_be_created_with_an_inactive_category(self):
        inactive_category = Category.objects.using("catalog").create(
            company_id=1,
            name="Archived Category",
            is_active=False,
        )

        response = self.client.post(
            "/api/catalog/products/",
            {
                "category": inactive_category.id,
                "name": "Product In Archived Category",
                "sku": "INACTIVE-CAT-001",
                "purchase_price": "5.00",
                "selling_price": "8.00",
                "unit": "unit",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(
            Product.objects.using("catalog").filter(
                company_id=1,
                sku="INACTIVE-CAT-001",
            ).exists()
        )

    def test_category_list_only_returns_current_company_categories(self):
        response = self.client.get("/api/catalog/categories/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            {item["id"] for item in response.data},
            {self.own_category.id},
        )

    def test_other_company_category_detail_is_hidden(self):
        response = self.client.get(
            f"/api/catalog/categories/{self.other_category.id}/"
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
