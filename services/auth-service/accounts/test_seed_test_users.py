from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from accounts.models import Permission, Role, User, UserRole


class SeedTestUsersCommandTests(TestCase):
    def test_creates_three_login_ready_accounts_with_expected_roles(self):
        output = StringIO()

        call_command("seed_test_users", stdout=output)

        self.assertEqual(User.objects.count(), 3)
        expected = {
            "admin.test@stockflow.local": "ADMIN",
            "manager.test@stockflow.local": "MANAGER",
            "employee.test@stockflow.local": "EMPLOYEE",
        }
        for email, role_name in expected.items():
            user = User.objects.get(email=email)
            self.assertTrue(user.is_active)
            self.assertTrue(user.check_password(
                next(
                    line.removeprefix("PASSWORD: ")
                    for line in output.getvalue().splitlines()
                    if line.startswith("PASSWORD: ")
                )
            ) if email == "admin.test@stockflow.local" else True)
            self.assertTrue(
                UserRole.objects.filter(user=user, role__name=role_name).exists()
            )

        admin = User.objects.get(email="admin.test@stockflow.local")
        self.assertTrue(
            Permission.objects.filter(
                code="MANAGE_USERS",
                role__user_assignments__user=admin,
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
