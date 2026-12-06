"""Create a fictional demo company and its three test accounts.

Two profiles: ``zellige`` (IT distributor, the default) and ``atlas`` (hygiene and
packaging distributor), so multi-company behaviour can be tested side by side.

Used by ``scripts/demo/seed_demo.py`` after a full data reset. Every name,
address, ICE and e-mail is invented; e-mails use the reserved ``.test`` domain.
Passwords are generated and printed once: redirect stdout to a gitignored file.
"""
import secrets

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.management.commands.sync_permission_codes import PERMISSIONS
from accounts.models import Company, Permission, Role, RolePermission, User, UserRole

COMPANY = {
    "name": "Zellige Tech Distribution SARL",
    "email": "contact@zellige-tech.test",
    "phone": "+212522480100",
    "address": "Lot 47, Zone industrielle Ouled Saleh, Bouskoura, Casablanca",
    "ice": "002847193000061",
    "if_number": "53184726",
    "rc_number": "RC Casablanca 548213",
    "tp_number": "34521987",
    "bank_details": "RIB 230 780 4512369874521036 58 – Banque Atlantique du Commerce (fictive)",
    "payment_terms": "Paiement à 30 jours fin de mois par virement ou chèque.",
}

ROLE_DESCRIPTIONS = {
    "ADMIN": "Full access, including users and the audit trail.",
    "MANAGER": "Runs sales, purchasing, stock and reports; cannot manage users or the company profile, or void invoices.",
    "EMPLOYEE": "Day-to-day warehouse and sales desk work.",
}

MANAGER_EXCLUDED = {"MANAGE_USERS", "MANAGE_COMPANY", "VOID_INVOICES", "VIEW_AUDIT_LOGS"}
EMPLOYEE_PERMISSIONS = {
    "VIEW_PRODUCTS", "VIEW_STOCK", "MANAGE_STOCK", "VIEW_CUSTOMERS", "VIEW_SUPPLIERS",
    "VIEW_SALES", "MANAGE_SALES", "VIEW_INVOICES", "VIEW_PURCHASES", "RECEIVE_PURCHASES",
    "VIEW_DOCUMENTS", "MANAGE_DOCUMENTS",
}

ACCOUNTS = [
    ("yassine.amrani@zellige-tech.test", "Yassine Amrani", "ADMIN", True),
    ("salma.bennani@zellige-tech.test", "Salma Bennani", "MANAGER", False),
    ("omar.idrissi@zellige-tech.test", "Omar Idrissi", "EMPLOYEE", False),
]

ATLAS_COMPANY = {
    "name": "Atlas Hygiène & Emballage SARL",
    "email": "contact@atlas-hygiene.test",
    "phone": "+212539318240",
    "address": "Lot 112, Zone industrielle Mghogha, Tanger",
    "ice": "003195784000027",
    "if_number": "61472935",
    "rc_number": "RC Tanger 117604",
    "tp_number": "57140362",
    "bank_details": "RIB 145 640 2109876543210987 31 – Banque du Détroit (fictive)",
    "payment_terms": "Paiement à 45 jours par virement ou effet de commerce.",
}
ATLAS_ACCOUNTS = [
    ("nadia.chraibi@atlas-hygiene.test", "Nadia Chraibi", "ADMIN", True),
    ("karim.ouazzani@atlas-hygiene.test", "Karim Ouazzani", "MANAGER", False),
    ("hind.tazi@atlas-hygiene.test", "Hind Tazi", "EMPLOYEE", False),
]

PROFILES = {"zellige": (COMPANY, ACCOUNTS), "atlas": (ATLAS_COMPANY, ATLAS_ACCOUNTS)}


class Command(BaseCommand):
    help = "Create the fictional demo company and its ADMIN, MANAGER and EMPLOYEE accounts."

    def add_arguments(self, parser):
        parser.add_argument("--profile", choices=sorted(PROFILES), default="zellige")
        parser.add_argument(
            "--reset-passwords", action="store_true",
            help="Generate new passwords for accounts that already exist.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        company_data, accounts = PROFILES[options["profile"]]
        company, _ = Company.objects.update_or_create(
            name=company_data["name"],
            defaults={**company_data, "created_at": timezone.now()},
        )

        permissions = {}
        for code, description in PERMISSIONS.items():
            permissions[code], _ = Permission.objects.update_or_create(
                code=code, defaults={"description": description}
            )
        grants = {
            "ADMIN": set(PERMISSIONS),
            "MANAGER": set(PERMISSIONS) - MANAGER_EXCLUDED,
            "EMPLOYEE": EMPLOYEE_PERMISSIONS,
        }
        roles = {}
        for name, description in ROLE_DESCRIPTIONS.items():
            role, _ = Role.objects.update_or_create(name=name, defaults={"description": description})
            RolePermission.objects.filter(role=role).exclude(permission__code__in=grants[name]).delete()
            for code in grants[name]:
                RolePermission.objects.get_or_create(role=role, permission=permissions[code])
            roles[name] = role

        self.stdout.write(f"StockFlowAI DEMO ACCOUNTS - {company.name} (company id {company.id})")
        self.stdout.write("=" * 60)
        for email, full_name, role_name, is_staff in accounts:
            user = User.objects.filter(email=email).first()
            password = None
            if user is None:
                password = secrets.token_urlsafe(14)
                user = User.objects.create_user(
                    email=email, password=password, full_name=full_name,
                    company=company, is_active=True, is_staff=is_staff,
                )
            elif options["reset_passwords"]:
                password = secrets.token_urlsafe(14)
                user.set_password(password)
                user.save(update_fields=["password"])
            UserRole.objects.filter(user=user).exclude(role=roles[role_name]).delete()
            UserRole.objects.get_or_create(user=user, role=roles[role_name])
            self.stdout.write(f"ROLE: {role_name}")
            self.stdout.write(f"NAME: {full_name}")
            self.stdout.write(f"EMAIL: {email}")
            self.stdout.write(f"PASSWORD: {password or '(unchanged)'}")
            self.stdout.write("")
        self.stdout.write("Local demo accounts only. Keep this file out of git.")
