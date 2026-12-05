from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from accounts.models import Permission, RolePermission, User, UserRole
from accounts.management.commands.sync_permission_codes import PERMISSIONS


class SeedTestUsersCommandTests(TestCase):
    def test_creates_three_login_ready_accounts_with_expected_roles(self):
        output = StringIO()
        call_command("seed_test_users", stdout=output)

        credentials = {}
        current_email = None
        for line in output.getvalue().splitlines():
            if line.startswith("EMAIL: "):
                current_email = line.removeprefix("EMAIL: ")
            elif line.startswith("PASSWORD: ") and current_email:
                credentials[current_email] = line.removeprefix("PASSWORD: ")

        expected = {
            "admin.test@stockflow.local": "ADMIN",
            "manager.test@stockflow.local": "MANAGER",
            "employee.test@stockflow.local": "EMPLOYEE",
        }
        self.assertEqual(User.objects.count(), 3)
        self.assertEqual(set(credentials), set(expected))

        for email, role_name in expected.items():
            user = User.objects.get(email=email)
            self.assertTrue(user.is_active)
            self.assertTrue(user.check_password(credentials[email]))
            self.assertTrue(
                UserRole.objects.filter(user=user, role__name=role_name).exists()
            )

        admin = User.objects.get(email="admin.test@stockflow.local")
        admin_permission_codes = set(
            RolePermission.objects.filter(role__user_assignments__user=admin)
            .values_list("permission__code", flat=True)
        )
        self.assertEqual(admin_permission_codes, set(PERMISSIONS))
        self.assertTrue(
            Permission.objects.filter(
                code="VIEW_PRODUCTS",
                role_assignments__role__user_assignments__user=admin,
            ).exists()
        )

    def test_repeat_run_does_not_change_existing_passwords(self):
        first_output = StringIO()
        call_command("seed_test_users", stdout=first_output)
        admin = User.objects.get(email="admin.test@stockflow.local")
        old_hash = admin.password

        second_output = StringIO()
        call_command("seed_test_users", stdout=second_output)

        admin.refresh_from_db()
        self.assertEqual(admin.password, old_hash)
        self.assertIn("password left unchanged", second_output.getvalue())
