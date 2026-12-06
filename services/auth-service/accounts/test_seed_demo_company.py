from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from accounts.management.commands.seed_demo_company import ACCOUNTS, EMPLOYEE_PERMISSIONS, MANAGER_EXCLUDED
from accounts.management.commands.sync_permission_codes import PERMISSIONS
from accounts.models import Company, User


def parse_credentials(text):
    credentials, email = {}, None
    for line in text.splitlines():
        if line.startswith("EMAIL: "):
            email = line.removeprefix("EMAIL: ")
        elif line.startswith("PASSWORD: ") and email:
            credentials[email] = line.removeprefix("PASSWORD: ")
    return credentials


class SeedDemoCompanyTests(TestCase):
    def run_command(self, *args):
        out = StringIO()
        call_command("seed_demo_company", *args, stdout=out)
        return parse_credentials(out.getvalue())

    def test_creates_one_company_and_three_login_ready_accounts(self):
        credentials = self.run_command()
        self.assertEqual(Company.objects.count(), 1)
        self.assertEqual(User.objects.count(), 3)
        company = Company.objects.get()
        for email, _name, _role, _staff in ACCOUNTS:
            user = User.objects.get(email=email)
            self.assertEqual(user.company_id, company.id)
            self.assertTrue(user.check_password(credentials[email]))

    def test_roles_get_least_privilege_permissions(self):
        self.run_command()
        from accounts.views import user_permission_codes

        expected = {
            "ADMIN": set(PERMISSIONS),
            "MANAGER": set(PERMISSIONS) - MANAGER_EXCLUDED,
            "EMPLOYEE": EMPLOYEE_PERMISSIONS,
        }
        for email, _name, role, _staff in ACCOUNTS:
            self.assertEqual(set(user_permission_codes(User.objects.get(email=email))), expected[role], role)

    def test_rerun_keeps_passwords_and_creates_no_duplicates(self):
        first = self.run_command()
        second = self.run_command()
        self.assertEqual(User.objects.count(), 3)
        self.assertEqual(Company.objects.count(), 1)
        self.assertTrue(all(value == "(unchanged)" for value in second.values()))
        for email, password in first.items():
            self.assertTrue(User.objects.get(email=email).check_password(password))

    def test_reset_passwords_rotates_them(self):
        first = self.run_command()
        rotated = self.run_command("--reset-passwords")
        for email in first:
            self.assertNotEqual(first[email], rotated[email])
            self.assertTrue(User.objects.get(email=email).check_password(rotated[email]))

    def test_second_profile_creates_a_separate_company(self):
        from accounts.management.commands.seed_demo_company import ATLAS_ACCOUNTS

        self.run_command()
        credentials = self.run_command("--profile", "atlas")
        self.assertEqual(Company.objects.count(), 2)
        self.assertEqual(User.objects.count(), 6)
        atlas = Company.objects.get(name__startswith="Atlas")
        for email, _name, _role, _staff in ATLAS_ACCOUNTS:
            user = User.objects.get(email=email)
            self.assertEqual(user.company_id, atlas.id)
            self.assertTrue(user.check_password(credentials[email]))
        self.assertEqual(User.objects.filter(company=atlas).count(), 3)
