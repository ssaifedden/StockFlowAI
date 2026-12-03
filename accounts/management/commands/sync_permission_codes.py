from django.core.management.base import BaseCommand
from django.db import transaction

from accounts.models import Permission, Role, RolePermission


PERMISSION_CATALOG = {
    "VIEW_PRODUCTS": "View product and category data.",
    "MANAGE_PRODUCTS": "Create, update, and delete product and category data.",
    "MANAGE_USERS": "Create and manage users and their role assignments.",
    "VIEW_STOCK": "View warehouses, stock balances, and stock movements.",
    "MANAGE_STOCK": "Receive, issue, and adjust stock.",
    "MANAGE_WAREHOUSES": "Create and manage warehouses.",
    "VIEW_CUSTOMERS": "View customer records.",
    "MANAGE_CUSTOMERS": "Create, update, and deactivate customer records.",
    "VIEW_SUPPLIERS": "View supplier records.",
    "MANAGE_SUPPLIERS": "Create, update, and deactivate supplier records.",
    "VIEW_SALES": "View sales orders.",
    "MANAGE_SALES": "Create, update, confirm, and cancel sales orders.",
    "VIEW_INVOICES": "View sales invoices and invoice reports.",
    "MANAGE_INVOICES": "Issue invoices from confirmed sales orders.",
    "VOID_INVOICES": "Void eligible unpaid sales invoices with a documented reason.",
    "RECORD_INVOICE_PAYMENTS": "Record and review invoice payment transactions.",
    "VIEW_PURCHASES": "View purchase orders, goods receipts, and supplier returns.",
    "MANAGE_PURCHASES": "Create, update, submit, and cancel purchase orders.",
    "APPROVE_PURCHASES": "Approve submitted purchase orders.",
    "RECEIVE_PURCHASES": "Record supplier goods receipts and increase stock.",
    "RETURN_PURCHASES": "Create supplier return requests.",
    "APPROVE_PURCHASE_RETURNS": "Approve supplier returns and deduct returned stock.",
    "VIEW_REPORTS": "View company-scoped dashboard and aggregated business reports.",
    "VIEW_AUDIT_LOGS": "View company-scoped audit events.",
}


class Command(BaseCommand):
    help = (
        "Synchronize StockFlowAI API permission codes. By default this only "
        "creates/updates catalogue entries. Use --grant-admin to grant the "
        "catalogue to roles named ADMIN."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--grant-admin",
            action="store_true",
            help="Grant every catalogue permission to each ADMIN role.",
        )

    def handle(self, *args, **options):
        created_count = 0
        updated_count = 0
        unchanged_count = 0
        permission_ids = {}

        with transaction.atomic(using="default"):
            for code, description in PERMISSION_CATALOG.items():
                permission = Permission.objects.using("default").filter(
                    code=code
                ).order_by("id").first()

                if permission is None:
                    permission = Permission.objects.using("default").create(
                        code=code,
                        description=description,
                    )
                    created_count += 1
                    self.stdout.write(self.style.SUCCESS(f"Created {code}"))
                else:
                    if permission.description != description:
                        permission.description = description
                        permission.save(
                            using="default",
                            update_fields=["description"],
                        )
                        updated_count += 1
                        self.stdout.write(self.style.SUCCESS(f"Updated {code}"))
                    else:
                        unchanged_count += 1

                permission_ids[code] = permission.pk

            self.stdout.write(
                self.style.SUCCESS(
                    f"Permission catalog synced: {created_count} created, "
                    f"{updated_count} updated, {unchanged_count} unchanged."
                )
            )

            if not options.get("grant_admin"):
                self.stdout.write(
                    self.style.WARNING(
                        "No role grants changed. Re-run with --grant-admin "
                        "to grant this catalogue to ADMIN roles."
                    )
                )
                return

            admin_roles = list(
                Role.objects.using("default").filter(name__iexact="ADMIN")
            )
            if not admin_roles:
                self.stdout.write(
                    self.style.WARNING(
                        "No ADMIN role found; no role permissions were granted."
                    )
                )
                return

            granted_count = 0
            for role in admin_roles:
                for permission_id in permission_ids.values():
                    grant, created = RolePermission.objects.using("default").get_or_create(
                        role_id=role.pk,
                        permission_id=permission_id,
                    )
                    if created:
                        granted_count += 1

            self.stdout.write(
                self.style.SUCCESS(
                    f"Granted {granted_count} new permission(s) across "
                    f"{len(admin_roles)} ADMIN role(s). Existing grants were preserved."
                )
            )
