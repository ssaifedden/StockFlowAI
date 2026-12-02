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
