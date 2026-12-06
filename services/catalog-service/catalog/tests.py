from decimal import Decimal

from django.test import SimpleTestCase, TestCase, override_settings
from rest_framework.test import APIClient

from eventing.models import OutboxEvent
from stockflow_common.authentication import Principal

from .models import Category, Product

COMPANY_A = 1
COMPANY_B = 2
ALL_PERMS = frozenset({"VIEW_PRODUCTS", "MANAGE_PRODUCTS"})
SERVICE_SECRET = "test-service-secret"


def make_principal(company_id=COMPANY_A, permissions=ALL_PERMS, user_id=10):
    return Principal(user_id, company_id, f"user{user_id}@example.com", "Test User", ("ADMIN",), frozenset(permissions))


def client_for(principal):
    client = APIClient()
    client.force_authenticate(user=principal)
    return client


class ServiceHealthTests(SimpleTestCase):
    def test_health_endpoint_is_public_and_identifies_service(self):
        response = APIClient().get("/health/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["service"], "catalog-service")
        self.assertEqual(response.data["status"], "ok")


class CatalogTestBase(TestCase):
    def setUp(self):
        self.client_a = client_for(make_principal(COMPANY_A))
        self.client_b = client_for(make_principal(COMPANY_B, user_id=20))
        self.cat_a = Category.objects.create(company_id=COMPANY_A, name="Drinks")
        self.cat_b = Category.objects.create(company_id=COMPANY_B, name="Tools")
        self.product_a = Product.objects.create(
            company_id=COMPANY_A, category=self.cat_a, name="Water", sku="SKU-1",
            purchase_price=Decimal("2.00"), selling_price=Decimal("3.50"), tax_rate=Decimal("20"),
        )
        self.product_b = Product.objects.create(
            company_id=COMPANY_B, category=self.cat_b, name="Hammer", sku="SKU-1",
            purchase_price=Decimal("40.00"), selling_price=Decimal("60.00"),
        )

    def product_payload(self, **overrides):
        payload = {
            "category": self.cat_a.id, "name": "Juice", "sku": "SKU-2",
            "purchase_price": "5.00", "selling_price": "8.00", "tax_rate": "20.00",
        }
        payload.update(overrides)
        return payload


class AuthenticationAndPermissionTests(CatalogTestBase):
    """Unauthenticated calls get 401; VIEW_PRODUCTS reads, MANAGE_PRODUCTS writes."""

    def test_unauthenticated_request_is_rejected_with_401(self):
        response = APIClient().get("/api/catalog/products/")
        self.assertEqual(response.status_code, 401)

    def test_user_without_view_permission_cannot_list_products(self):
        client = client_for(make_principal(permissions={"MANAGE_PRODUCTS"}))
        self.assertEqual(client.get("/api/catalog/products/").status_code, 403)
        self.assertEqual(client.get("/api/catalog/categories/").status_code, 403)

    def test_view_only_user_can_read_but_not_write(self):
        client = client_for(make_principal(permissions={"VIEW_PRODUCTS"}))
        self.assertEqual(client.get("/api/catalog/products/").status_code, 200)
        self.assertEqual(client.post("/api/catalog/products/", self.product_payload(), format="json").status_code, 403)
        self.assertEqual(client.post("/api/catalog/categories/", {"name": "New"}, format="json").status_code, 403)
        self.assertEqual(client.delete(f"/api/catalog/products/{self.product_a.id}/").status_code, 403)
        self.product_a.refresh_from_db()
        self.assertTrue(self.product_a.is_active)


class CategoryApiTests(CatalogTestBase):
    """Category CRUD, scoped to the caller's company."""

    def test_list_returns_only_own_company_categories_sorted_by_name(self):
        Category.objects.create(company_id=COMPANY_A, name="Bakery")
        response = self.client_a.get("/api/catalog/categories/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual([c["name"] for c in response.data], ["Bakery", "Drinks"])

    def test_create_assigns_authenticated_company_and_ignores_body_company_id(self):
        response = self.client_a.post("/api/catalog/categories/", {"name": "Snacks", "company_id": COMPANY_B}, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(Category.objects.get(pk=response.data["id"]).company_id, COMPANY_A)

    def test_create_without_name_returns_400(self):
        response = self.client_a.post("/api/catalog/categories/", {"description": "x"}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("name", response.data)

    def test_same_category_name_is_allowed_in_another_company(self):
        response = self.client_b.post("/api/catalog/categories/", {"name": "Drinks"}, format="json")
        self.assertEqual(response.status_code, 201)

    def test_duplicate_category_name_in_same_company_returns_400(self):
        response = self.client_a.post("/api/catalog/categories/", {"name": "drinks "}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("name", response.data)

    def test_category_can_keep_its_own_name_on_update(self):
        response = self.client_a.patch(f"/api/catalog/categories/{self.cat_a.id}/", {"name": "Drinks"}, format="json")
        self.assertEqual(response.status_code, 200)

    def test_update_and_retrieve_category(self):
        response = self.client_a.patch(f"/api/catalog/categories/{self.cat_a.id}/", {"description": "Cold drinks"}, format="json")
        self.assertEqual(response.status_code, 200)
        response = self.client_a.get(f"/api/catalog/categories/{self.cat_a.id}/")
        self.assertEqual(response.data["description"], "Cold drinks")

    def test_delete_empty_category_returns_204(self):
        empty = Category.objects.create(company_id=COMPANY_A, name="Empty")
        response = self.client_a.delete(f"/api/catalog/categories/{empty.id}/")
        self.assertEqual(response.status_code, 204)
        self.assertFalse(Category.objects.filter(pk=empty.id).exists())

    def test_delete_category_with_products_returns_409(self):
        response = self.client_a.delete(f"/api/catalog/categories/{self.cat_a.id}/")
        self.assertEqual(response.status_code, 409)
        self.assertTrue(Category.objects.filter(pk=self.cat_a.id).exists())

    def test_other_company_category_is_invisible_and_untouchable(self):
        url = f"/api/catalog/categories/{self.cat_b.id}/"
        self.assertEqual(self.client_a.get(url).status_code, 404)
        self.assertEqual(self.client_a.patch(url, {"name": "Hacked"}, format="json").status_code, 404)
        self.assertEqual(self.client_a.delete(url).status_code, 404)
        self.cat_b.refresh_from_db()
        self.assertEqual(self.cat_b.name, "Tools")


class ProductApiTests(CatalogTestBase):
    """Product CRUD, validation, SKU uniqueness per company and soft delete."""

    def test_list_returns_only_own_company_products_with_category_name(self):
        response = self.client_a.get("/api/catalog/products/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual([p["id"] for p in response.data], [self.product_a.id])
        self.assertEqual(response.data[0]["category_name"], "Drinks")

    def test_create_product_assigns_authenticated_company(self):
        response = self.client_a.post("/api/catalog/products/", self.product_payload(company_id=COMPANY_B), format="json")
        self.assertEqual(response.status_code, 201, response.data)
        product = Product.objects.get(pk=response.data["id"])
        self.assertEqual(product.company_id, COMPANY_A)
        self.assertEqual(product.selling_price, Decimal("8.00"))

    def test_duplicate_sku_in_same_company_returns_400(self):
        response = self.client_a.post("/api/catalog/products/", self.product_payload(sku="SKU-1"), format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("sku", response.data)

    def test_same_sku_is_allowed_in_another_company(self):
        Product.objects.create(
            company_id=COMPANY_B, category=self.cat_b, name="Saw", sku="SAW-1",
            purchase_price=Decimal("10.00"), selling_price=Decimal("15.00"),
        )
        response = self.client_a.post("/api/catalog/products/", self.product_payload(sku="SAW-1"), format="json")
        self.assertEqual(response.status_code, 201, response.data)

    def test_updating_product_may_keep_its_own_sku(self):
        response = self.client_a.patch(f"/api/catalog/products/{self.product_a.id}/", {"sku": "SKU-1", "name": "Still water"}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["name"], "Still water")

    def test_negative_prices_and_out_of_range_tax_return_400(self):
        response = self.client_a.post(
            "/api/catalog/products/",
            self.product_payload(purchase_price="-1", selling_price="-2", tax_rate="101"),
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        for field in ("purchase_price", "selling_price", "tax_rate"):
            self.assertIn(field, response.data)

    def test_missing_required_fields_return_400(self):
        response = self.client_a.post("/api/catalog/products/", {"name": "Only name"}, format="json")
        self.assertEqual(response.status_code, 400)
        for field in ("category", "sku", "purchase_price", "selling_price"):
            self.assertIn(field, response.data)

    def test_cannot_use_category_from_another_company(self):
        response = self.client_a.post("/api/catalog/products/", self.product_payload(category=self.cat_b.id), format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("category", response.data)

    def test_cannot_assign_product_to_inactive_category(self):
        inactive = Category.objects.create(company_id=COMPANY_A, name="Archived", is_active=False)
        response = self.client_a.post("/api/catalog/products/", self.product_payload(category=inactive.id), format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("category", response.data)

    def test_delete_is_a_soft_deactivation(self):
        response = self.client_a.delete(f"/api/catalog/products/{self.product_a.id}/")
        self.assertEqual(response.status_code, 204)
        self.product_a.refresh_from_db()
        self.assertFalse(self.product_a.is_active)
        detail = self.client_a.get(f"/api/catalog/products/{self.product_a.id}/")
        self.assertEqual(detail.status_code, 200)
        self.assertFalse(detail.data["is_active"])

    def test_other_company_product_is_invisible_and_untouchable(self):
        url = f"/api/catalog/products/{self.product_b.id}/"
        self.assertEqual(self.client_a.get(url).status_code, 404)
        self.assertEqual(self.client_a.patch(url, {"name": "Hacked"}, format="json").status_code, 404)
        self.assertEqual(self.client_a.delete(url).status_code, 404)
        self.product_b.refresh_from_db()
        self.assertEqual(self.product_b.name, "Hammer")
        self.assertTrue(self.product_b.is_active)


class AuditOutboxTests(CatalogTestBase):
    """Authenticated mutations write an audit event to the outbox; reads do not."""

    def test_create_writes_audit_event_for_caller_company(self):
        response = self.client_a.post("/api/catalog/categories/", {"name": "Audited"}, format="json")
        self.assertEqual(response.status_code, 201)
        event = OutboxEvent.objects.get(event_type="audit.catalog.api_mutation")
        self.assertEqual(event.payload["company_id"], COMPANY_A)
        self.assertEqual(event.payload["method"], "POST")
        self.assertEqual(event.payload["status_code"], 201)
        self.assertEqual(event.payload["actor_email"], "user10@example.com")

    def test_read_requests_are_not_audited(self):
        self.client_a.get("/api/catalog/products/")
        self.assertFalse(OutboxEvent.objects.exists())


@override_settings(AUTH_SERVICE_SHARED_SECRET=SERVICE_SECRET)
class InternalProductEndpointTests(CatalogTestBase):
    """Service-to-service endpoints require the shared service token."""

    def internal_post(self, product_id, data, token=SERVICE_SECRET):
        headers = {"HTTP_X_SERVICE_TOKEN": token} if token else {}
        return APIClient().post(f"/api/catalog/internal/validate-product/{product_id}/", data, format="json", **headers)

    def test_validation_rejects_missing_or_wrong_service_token(self):
        self.assertEqual(self.internal_post(self.product_a.id, {"company_id": COMPANY_A}, token=None).status_code, 403)
        self.assertEqual(self.internal_post(self.product_a.id, {"company_id": COMPANY_A}, token="wrong").status_code, 403)

    def test_validation_checks_product_ownership_and_active_flag(self):
        ok = self.internal_post(self.product_a.id, {"company_id": COMPANY_A})
        self.assertEqual(ok.status_code, 200)
        self.assertTrue(ok.data["valid"])
        self.assertEqual(self.internal_post(self.product_a.id, {"company_id": COMPANY_B}).status_code, 404)
        self.assertEqual(self.internal_post(self.product_a.id, {"company_id": "abc"}).status_code, 400)

        self.product_a.is_active = False
        self.product_a.save()
        self.assertEqual(self.internal_post(self.product_a.id, {"company_id": COMPANY_A}).status_code, 409)
        relaxed = self.internal_post(self.product_a.id, {"company_id": COMPANY_A, "require_active": "false"})
        self.assertEqual(relaxed.status_code, 200)
        self.assertFalse(relaxed.data["is_active"])

    def test_snapshot_returns_product_fields_with_token(self):
        url = f"/api/catalog/internal/product/{self.product_a.id}/"
        self.assertEqual(APIClient().get(url).status_code, 403)
        response = APIClient().get(url, HTTP_X_SERVICE_TOKEN=SERVICE_SECRET)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["sku"], "SKU-1")
        self.assertEqual(response.data["company_id"], COMPANY_A)
        self.assertEqual(APIClient().get("/api/catalog/internal/product/999999/", HTTP_X_SERVICE_TOKEN=SERVICE_SECRET).status_code, 404)
