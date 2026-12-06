from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from accounts.models import Company, Permission, Role, RolePermission, User, UserRole


class CompanyProfileTests(TestCase):
    def setUp(self):
        self.company = Company.objects.create(name="Tenant A", ice="001234567000089", created_at=timezone.now())
        self.other = Company.objects.create(name="Tenant B", created_at=timezone.now())
        admin_role = Role.objects.create(name="ADMIN")
        employee_role = Role.objects.create(name="EMPLOYEE")
        RolePermission.objects.create(role=admin_role, permission=Permission.objects.create(code="MANAGE_COMPANY"))
        self.admin = self._user("admin@a.test", admin_role)
        self.employee = self._user("employee@a.test", employee_role)

    def _user(self, email, role):
        user = User.objects.create_user(email=email, password="Strong-Test-Password-123!",
                                        full_name=email, company=self.company)
        UserRole.objects.create(user=user, role=role)
        return user

    def _client(self, user):
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Token {Token.objects.create(user=user).key}")
        return client

    def test_every_member_can_read_their_own_company(self):
        response = self._client(self.employee).get("/api/auth/company/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["name"], "Tenant A")
        self.assertEqual(response.data["ice"], "001234567000089")

    def test_manage_company_permission_is_required_to_edit(self):
        response = self._client(self.employee).patch("/api/auth/company/", {"name": "Hacked"}, format="json")
        self.assertEqual(response.status_code, 403)
        self.company.refresh_from_db()
        self.assertEqual(self.company.name, "Tenant A")

    def test_admin_edits_only_their_company_and_ice_is_validated(self):
        client = self._client(self.admin)
        self.assertEqual(client.patch("/api/auth/company/", {"ice": "12AB"}, format="json").status_code, 400)
        response = client.patch("/api/auth/company/", {"if_number": "53184726", "rc_number": "RC 1"}, format="json")
        self.assertEqual(response.status_code, 200)
        self.company.refresh_from_db()
        self.other.refresh_from_db()
        self.assertEqual(self.company.if_number, "53184726")
        self.assertEqual(self.other.if_number, "")

    @override_settings(SERVICE_SHARED_SECRET="internal-secret")
    def test_internal_company_endpoint_requires_the_service_secret(self):
        client = APIClient()
        url = f"/api/auth/internal/company/{self.company.id}/"
        self.assertEqual(client.get(url).status_code, 403)
        response = client.get(url, HTTP_X_SERVICE_TOKEN="internal-secret")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["name"], "Tenant A")
