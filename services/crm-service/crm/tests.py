from django.test import SimpleTestCase, TestCase, override_settings
from rest_framework.test import APIClient

from eventing.models import OutboxEvent
from stockflow_common.authentication import Principal

from .models import Customer, Supplier

COMPANY_A = 1
COMPANY_B = 2
ALL_PERMS = frozenset({"VIEW_CUSTOMERS", "MANAGE_CUSTOMERS", "VIEW_SUPPLIERS", "MANAGE_SUPPLIERS"})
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
        self.assertEqual(response.data["service"], "crm-service")
        self.assertEqual(response.data["status"], "ok")


class CRMTestBase(TestCase):
    def setUp(self):
        self.client_a = client_for(make_principal(COMPANY_A))
        self.client_b = client_for(make_principal(COMPANY_B, user_id=20))
        self.customer_a = Customer.objects.create(company_id=COMPANY_A, name="Atlas Market", email="atlas@example.com", phone="0600000001")
        self.customer_b = Customer.objects.create(company_id=COMPANY_B, name="Beta Shop", email="beta@example.com")
        self.supplier_a = Supplier.objects.create(company_id=COMPANY_A, name="Casa Foods", ice="001234567000089", lead_time_days=5)
        self.supplier_b = Supplier.objects.create(company_id=COMPANY_B, name="Delta Tools", ice="009999999000011")


class AuthenticationAndPermissionTests(CRMTestBase):
    """401 without credentials; customers and suppliers have separate view/manage codes."""

    def test_unauthenticated_request_is_rejected_with_401(self):
        self.assertEqual(APIClient().get("/api/crm/customers/").status_code, 401)
        self.assertEqual(APIClient().get("/api/crm/suppliers/").status_code, 401)

    def test_customer_permissions_do_not_grant_supplier_access(self):
        client = client_for(make_principal(permissions={"VIEW_CUSTOMERS", "MANAGE_CUSTOMERS"}))
        self.assertEqual(client.get("/api/crm/customers/").status_code, 200)
        self.assertEqual(client.get("/api/crm/suppliers/").status_code, 403)
        self.assertEqual(client.post("/api/crm/suppliers/", {"name": "X", "lead_time_days": 1}, format="json").status_code, 403)

    def test_view_only_user_cannot_create_update_or_delete(self):
        client = client_for(make_principal(permissions={"VIEW_CUSTOMERS", "VIEW_SUPPLIERS"}))
        self.assertEqual(client.get(f"/api/crm/customers/{self.customer_a.id}/").status_code, 200)
        self.assertEqual(client.post("/api/crm/customers/", {"name": "New", "credit_limit": "0"}, format="json").status_code, 403)
        self.assertEqual(client.patch(f"/api/crm/customers/{self.customer_a.id}/", {"name": "X"}, format="json").status_code, 403)
        self.assertEqual(client.delete(f"/api/crm/suppliers/{self.supplier_a.id}/").status_code, 403)
        self.supplier_a.refresh_from_db()
        self.assertTrue(self.supplier_a.is_active)

    def test_user_without_view_permission_cannot_list(self):
        client = client_for(make_principal(permissions={"MANAGE_CUSTOMERS"}))
        self.assertEqual(client.get("/api/crm/customers/").status_code, 403)


class CustomerApiTests(CRMTestBase):
    """Customer CRUD, validation, search and soft delete."""

    def test_list_returns_only_own_active_customers(self):
        Customer.objects.create(company_id=COMPANY_A, name="Archived", is_active=False)
        response = self.client_a.get("/api/crm/customers/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual([c["id"] for c in response.data], [self.customer_a.id])

    def test_create_assigns_authenticated_company_and_ignores_body_company_id(self):
        response = self.client_a.post(
            "/api/crm/customers/",
            {"name": "Nour Retail", "email": "nour@example.com", "credit_limit": "1500.00", "company_id": COMPANY_B},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["company_id"], COMPANY_A)
        self.assertEqual(Customer.objects.get(pk=response.data["id"]).company_id, COMPANY_A)

    def test_create_validation_errors_return_400(self):
        response = self.client_a.post(
            "/api/crm/customers/",
            {"email": "not-an-email", "credit_limit": "-10", "ice": "1" * 16},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        for field in ("name", "email", "credit_limit", "ice"):
            self.assertIn(field, response.data)

    def test_retrieve_and_update_customer(self):
        url = f"/api/crm/customers/{self.customer_a.id}/"
        response = self.client_a.patch(url, {"phone": "0611111111", "credit_limit": "500.00"}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        response = self.client_a.get(url)
        self.assertEqual(response.data["phone"], "0611111111")
        self.assertEqual(response.data["credit_limit"], "500.00")

    def test_update_cannot_move_customer_to_another_company(self):
        url = f"/api/crm/customers/{self.customer_a.id}/"
        response = self.client_a.patch(url, {"company_id": COMPANY_B}, format="json")
        self.assertEqual(response.status_code, 200)
        self.customer_a.refresh_from_db()
        self.assertEqual(self.customer_a.company_id, COMPANY_A)

    def test_delete_is_soft_and_hides_customer(self):
        url = f"/api/crm/customers/{self.customer_a.id}/"
        self.assertEqual(self.client_a.delete(url).status_code, 204)
        self.customer_a.refresh_from_db()
        self.assertFalse(self.customer_a.is_active)
        self.assertEqual(self.client_a.get(url).status_code, 404)
        self.assertEqual(self.client_a.get("/api/crm/customers/").data, [])

    def test_search_matches_name_email_and_phone(self):
        Customer.objects.create(company_id=COMPANY_A, name="Zeta Grocery", email="zeta@shop.ma", phone="0522000000")
        names = lambda q: [c["name"] for c in self.client_a.get("/api/crm/customers/", {"search": q}).data]
        self.assertEqual(names("atlas"), ["Atlas Market"])
        self.assertEqual(names("shop.ma"), ["Zeta Grocery"])
        self.assertEqual(names("0522"), ["Zeta Grocery"])

    def test_search_never_returns_other_company_rows(self):
        response = self.client_a.get("/api/crm/customers/", {"search": "Beta"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, [])

    def test_other_company_customer_is_invisible_and_untouchable(self):
        url = f"/api/crm/customers/{self.customer_b.id}/"
        self.assertEqual(self.client_a.get(url).status_code, 404)
        self.assertEqual(self.client_a.put(url, {"name": "Hacked", "credit_limit": "0"}, format="json").status_code, 404)
        self.assertEqual(self.client_a.delete(url).status_code, 404)
        self.customer_b.refresh_from_db()
        self.assertEqual(self.customer_b.name, "Beta Shop")
        self.assertTrue(self.customer_b.is_active)


class PaginationTests(CRMTestBase):
    """Lists are paged only when the caller asks (?page / ?page_size); otherwise a plain list."""

    def setUp(self):
        super().setUp()
        for index in range(5):
            Customer.objects.create(company_id=COMPANY_A, name=f"Paged customer {index}")

    def test_without_page_parameters_the_list_is_plain(self):
        response = self.client_a.get("/api/crm/customers/")
        self.assertEqual(response.status_code, 200)
        self.assertIsInstance(response.data, list)

    def test_page_size_returns_a_page_with_count(self):
        total = Customer.objects.filter(company_id=COMPANY_A, is_active=True).count()
        response = self.client_a.get("/api/crm/customers/", {"page_size": 2})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], total)
        self.assertEqual(len(response.data["results"]), 2)
        self.assertIsNotNone(response.data["next"])

    def test_page_and_search_combine_and_stay_in_company(self):
        response = self.client_a.get("/api/crm/customers/", {"page": 1, "page_size": 10, "search": "Paged"})
        self.assertEqual(response.data["count"], 5)
        self.assertTrue(all(row["company_id"] == COMPANY_A for row in response.data["results"]))

    def test_suppliers_page_too(self):
        response = self.client_a.get("/api/crm/suppliers/", {"page_size": 1})
        self.assertIn("results", response.data)


class SupplierApiTests(CRMTestBase):
    """Supplier CRUD, validation, ICE search and soft delete."""

    def test_list_returns_only_own_active_suppliers(self):
        Supplier.objects.create(company_id=COMPANY_A, name="Old Supplier", is_active=False)
        response = self.client_a.get("/api/crm/suppliers/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual([s["id"] for s in response.data], [self.supplier_a.id])

    def test_create_supplier_assigns_authenticated_company(self):
        response = self.client_a.post(
            "/api/crm/suppliers/",
            {"name": "Rif Packaging", "ice": "002222222000033", "lead_time_days": 7, "company_id": COMPANY_B},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(Supplier.objects.get(pk=response.data["id"]).company_id, COMPANY_A)

    def test_negative_lead_time_or_missing_fields_return_400(self):
        response = self.client_a.post("/api/crm/suppliers/", {"lead_time_days": -1}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("name", response.data)
        self.assertIn("lead_time_days", response.data)

    def test_search_by_ice(self):
        response = self.client_a.get("/api/crm/suppliers/", {"search": "001234567"})
        self.assertEqual([s["name"] for s in response.data], ["Casa Foods"])
        # Company B's supplier ICE is not reachable from company A.
        self.assertEqual(self.client_a.get("/api/crm/suppliers/", {"search": "009999999"}).data, [])

    def test_update_and_soft_delete_supplier(self):
        url = f"/api/crm/suppliers/{self.supplier_a.id}/"
        response = self.client_a.patch(url, {"lead_time_days": 12}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["lead_time_days"], 12)
        self.assertEqual(self.client_a.delete(url).status_code, 204)
        self.supplier_a.refresh_from_db()
        self.assertFalse(self.supplier_a.is_active)
        self.assertEqual(self.client_a.get(url).status_code, 404)

    def test_other_company_supplier_is_invisible_and_untouchable(self):
        url = f"/api/crm/suppliers/{self.supplier_b.id}/"
        self.assertEqual(self.client_a.get(url).status_code, 404)
        self.assertEqual(self.client_a.patch(url, {"name": "Hacked"}, format="json").status_code, 404)
        self.assertEqual(self.client_a.delete(url).status_code, 404)
        self.supplier_b.refresh_from_db()
        self.assertEqual(self.supplier_b.name, "Delta Tools")
        self.assertTrue(self.supplier_b.is_active)


class AuditOutboxTests(CRMTestBase):
    """Authenticated mutations write an audit event to the outbox; reads do not."""

    def test_delete_writes_audit_event_for_caller_company(self):
        response = self.client_a.delete(f"/api/crm/customers/{self.customer_a.id}/")
        self.assertEqual(response.status_code, 204)
        event = OutboxEvent.objects.get(event_type="audit.crm.api_mutation")
        self.assertEqual(event.payload["company_id"], COMPANY_A)
        self.assertEqual(event.payload["method"], "DELETE")
        self.assertEqual(event.payload["actor_id"], 10)
        self.assertEqual(event.payload["resource"], "api/crm/customers")

    def test_read_requests_are_not_audited(self):
        self.client_a.get("/api/crm/suppliers/")
        self.assertFalse(OutboxEvent.objects.exists())


@override_settings(AUTH_SERVICE_SHARED_SECRET=SERVICE_SECRET)
class InternalSnapshotTests(CRMTestBase):
    """Service-to-service snapshots require the shared service token."""

    def test_snapshots_reject_missing_or_wrong_token(self):
        for url in (f"/api/crm/internal/customer/{self.customer_a.id}/", f"/api/crm/internal/supplier/{self.supplier_a.id}/"):
            self.assertEqual(APIClient().get(url).status_code, 403)
            self.assertEqual(APIClient().get(url, HTTP_X_SERVICE_TOKEN="wrong").status_code, 403)

    def test_snapshots_return_owner_company_and_404_for_unknown_ids(self):
        response = APIClient().get(f"/api/crm/internal/customer/{self.customer_a.id}/", HTTP_X_SERVICE_TOKEN=SERVICE_SECRET)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["company_id"], COMPANY_A)
        self.assertEqual(response.data["name"], "Atlas Market")
        response = APIClient().get(f"/api/crm/internal/supplier/{self.supplier_b.id}/", HTTP_X_SERVICE_TOKEN=SERVICE_SECRET)
        self.assertEqual(response.data["company_id"], COMPANY_B)
        self.assertEqual(APIClient().get("/api/crm/internal/customer/999999/", HTTP_X_SERVICE_TOKEN=SERVICE_SECRET).status_code, 404)
