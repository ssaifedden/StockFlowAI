from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from accounts.models import Company, Permission, Role, RolePermission, User, UserRole


class AuthApiSecurityTests(TestCase):
    def setUp(self):
        self.company_a = Company.objects.create(name="Tenant A", created_at=timezone.now())
        self.company_b = Company.objects.create(name="Tenant B", created_at=timezone.now())
        self.admin_role = Role.objects.create(name="ADMIN")
        self.manager_role = Role.objects.create(name="MANAGER")
        self.employee_role = Role.objects.create(name="EMPLOYEE")
        manage_users = Permission.objects.create(code="MANAGE_USERS")
        RolePermission.objects.create(role=self.admin_role, permission=manage_users)
        self.admin = User.objects.create_user(
            email="admin-a@example.test",
            password="Strong-Test-Password-123!",
            full_name="Tenant A Admin",
            company=self.company_a,
        )
        UserRole.objects.create(user=self.admin, role=self.admin_role)
        self.other_tenant_user = User.objects.create_user(
            email="user-b@example.test",
            password="Strong-Test-Password-123!",
            full_name="Tenant B User",
            company=self.company_b,
        )
        UserRole.objects.create(user=self.other_tenant_user, role=self.employee_role)
        self.client = APIClient()
        self.token = Token.objects.create(user=self.admin)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.token.key}")

    def test_users_list_is_scoped_to_authenticated_company(self):
        response = self.client.get("/api/auth/users/")

        self.assertEqual(response.status_code, 200)
        emails = {item["email"] for item in response.data["users"]}
        self.assertEqual(emails, {"admin-a@example.test"})
        self.assertNotIn("user-b@example.test", emails)

    def test_admin_cannot_update_user_from_another_company(self):
        response = self.client.patch(
            f"/api/auth/users/{self.other_tenant_user.id}/",
            {"full_name": "Compromised"},
            format="json",
        )

        self.assertEqual(response.status_code, 404)
        self.other_tenant_user.refresh_from_db()
        self.assertEqual(self.other_tenant_user.full_name, "Tenant B User")

    def test_created_user_always_belongs_to_authenticated_company(self):
        response = self.client.post(
            "/api/auth/users/create/",
            {
                "email": "new-user@example.test",
                "full_name": "New Tenant A User",
                "password": "Another-Strong-Password-123!",
                "role": "EMPLOYEE",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        created = User.objects.get(email="new-user@example.test")
        self.assertEqual(created.company_id, self.company_a.id)
        self.assertTrue(
            UserRole.objects.filter(user=created, role=self.employee_role).exists()
        )

    def test_logout_revokes_current_token(self):
        response = self.client.post("/api/auth/logout/")

        self.assertEqual(response.status_code, 204)
        self.assertFalse(Token.objects.filter(key=self.token.key).exists())
        follow_up = self.client.get("/api/auth/me/")
        self.assertEqual(follow_up.status_code, 401)

    def test_login_returns_token_for_valid_credentials(self):
        self.client.credentials()
        response = self.client.post(
            "/api/auth/login/",
            {
                "email": "admin-a@example.test",
                "password": "Strong-Test-Password-123!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["token"])
        self.assertEqual(response.data["user"]["company_id"], self.company_a.id)

    def test_non_admin_manager_cannot_create_privileged_account(self):
        manage_users = Permission.objects.get(code="MANAGE_USERS")
        RolePermission.objects.create(role=self.manager_role, permission=manage_users)
        manager = User.objects.create_user(
            email="manager-a@example.test",
            password="Another-Strong-Password-456!",
            full_name="Tenant A Manager",
            company=self.company_a,
        )
        UserRole.objects.create(user=manager, role=self.manager_role)
        manager_token = Token.objects.create(user=manager)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {manager_token.key}")

        response = self.client.post(
            "/api/auth/users/create/",
            {
                "email": "new-admin@example.test",
                "full_name": "Attempted Admin",
                "password": "Yet-Another-Strong-Password-789!",
                "role": "ADMIN",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 403)
        self.assertFalse(User.objects.filter(email="new-admin@example.test").exists())

    def test_user_cannot_deactivate_themselves(self):
        response = self.client.patch(
            f"/api/auth/users/{self.admin.id}/",
            {"is_active": False},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)

    def test_deactivating_another_user_revokes_all_their_tokens(self):
        target = User.objects.create_user(
            email="colleague-a@example.test",
            password="Strong-Test-Password-456!",
            full_name="Tenant A Colleague",
            company=self.company_a,
        )
        UserRole.objects.create(user=target, role=self.employee_role)
        target_token = Token.objects.create(user=target)

        response = self.client.patch(
            f"/api/auth/users/{target.id}/",
            {"is_active": False},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Token.objects.filter(user=target).exists())
        self.assertFalse(Token.objects.filter(key=target_token.key).exists())

    def test_introspection_requires_the_internal_service_secret(self):
        response = self.client.post(
            "/api/auth/internal/introspect/",
            {"token": self.token.key},
            format="json",
        )

        self.assertEqual(response.status_code, 403)

    @override_settings(SERVICE_SHARED_SECRET="test-internal-secret")
    def test_introspection_returns_tenant_scoped_identity_for_valid_service_secret(self):
        response = self.client.post(
            "/api/auth/internal/introspect/",
            {"token": self.token.key},
            format="json",
            HTTP_X_SERVICE_TOKEN="test-internal-secret",
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["active"])
        self.assertEqual(response.data["user"]["company_id"], self.company_a.id)
        self.assertIn("MANAGE_USERS", response.data["user"]["permissions"])

    @override_settings(SERVICE_SHARED_SECRET="test-internal-secret")
    def test_introspection_is_not_rate_limited(self):
        # Regression: the anonymous 30/hour throttle applied here and made
        # every service answer 503 after a few dozen requests.
        for _ in range(40):
            response = self.client.post(
                "/api/auth/internal/introspect/",
                {"token": self.token.key},
                format="json",
                HTTP_X_SERVICE_TOKEN="test-internal-secret",
            )
            self.assertEqual(response.status_code, 200)

    def test_me_returns_roles_and_permission_codes(self):
        response = self.client.get("/api/auth/me/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["company_id"], self.company_a.id)
        self.assertEqual(response.data["roles"], ["ADMIN"])
        self.assertEqual(response.data["permissions"], ["MANAGE_USERS"])
