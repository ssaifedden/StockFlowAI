import secrets

from django.core.management.base import BaseCommand
from django.utils import timezone

from accounts.models import Company, Permission, Role, RolePermission, User, UserRole
from accounts.management.commands.sync_permission_codes import PERMISSIONS


class Command(BaseCommand):
    help = (
        "Create isolated ADMIN, MANAGER and EMPLOYEE demo accounts for local testing. "
        "Generated passwords are printed once; redirect stdout to a gitignored file."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--reset-passwords",
            action="store_true",
            help="Generate new passwords for the three dedicated demo accounts.",
        )

    def handle(self, *args, **options):
        company, _ = Company.objects.get_or_create(
            name="StockFlowAI Test Company",
            defaults={
                "email": "test-company@stockflow.local",
                "created_at": timezone.now(),
            },
        )

        role_specs = {
            "ADMIN": "Local test administrator",
            "MANAGER": "Local test manager",
            "EMPLOYEE": "Local test employee",
        }
        roles = {}
        for name, description in role_specs.items():
            roles[name], _ = Role.objects.get_or_create(
                name=name, defaults={"description": description}
            )

        # Keep the local ADMIN account usable across every extracted service.
        # Synchronize definitions and grant the full catalog only to ADMIN;
        # MANAGER and EMPLOYEE retain their intentionally restricted access.
        for code, description in PERMISSIONS.items():
            permission, _ = Permission.objects.get_or_create(
                code=code, defaults={"description": description}
            )
            RolePermission.objects.get_or_create(
                role=roles["ADMIN"], permission=permission
            )

        accounts = [
            ("admin.test@stockflow.local", "StockFlow Test Admin", "ADMIN", True),
            ("manager.test@stockflow.local", "StockFlow Test Manager", "MANAGER", False),
            ("employee.test@stockflow.local", "StockFlow Test Employee", "EMPLOYEE", False),
        ]

        self.stdout.write("StockFlowAI LOCAL TEST ACCOUNTS")
        self.stdout.write("================================")
        for email, full_name, role_name, is_staff in accounts:
            user = User.objects.filter(email=email).first()
            if user is None:
                password = secrets.token_urlsafe(18)
                user = User.objects.create_user(
                    email=email,
                    password=password,
                    full_name=full_name,
                    company=company,
                    is_active=True,
                    is_staff=is_staff,
                )
                UserRole.objects.get_or_create(user=user, role=roles[role_name])
                self.stdout.write(f"ROLE: {role_name}")
                self.stdout.write(f"EMAIL: {email}")
                self.stdout.write(f"PASSWORD: {password}")
                self.stdout.write("")
                continue

            if user.company_id != company.id:
                self.stderr.write(
                    self.style.WARNING(
                        f"SKIPPED {email}: existing account belongs to another company."
                    )
                )
                continue

            UserRole.objects.get_or_create(user=user, role=roles[role_name])
            if options["reset_passwords"]:
                password = secrets.token_urlsafe(18)
                user.set_password(password)
                user.is_active = True
                user.is_staff = is_staff
                user.save(update_fields=["password", "is_active", "is_staff"])
                self.stdout.write(f"ROLE: {role_name}")
                self.stdout.write(f"EMAIL: {email}")
                self.stdout.write(f"PASSWORD: {password}")
                self.stdout.write("")
            else:
                self.stdout.write(
                    f"EXISTS: {email} ({role_name}); password left unchanged. "
                    "Use --reset-passwords to rotate demo credentials."
                )

        self.stdout.write(self.style.SUCCESS(
            "Demo account provisioning finished. These accounts are for local testing only."
        ))
