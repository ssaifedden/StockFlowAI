from django.core.management.base import BaseCommand

from accounts.models import Permission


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
    "MANAGE_INVOICES": "Issue invoices from confirmed sales orders.",\n    "VOID_INVOICES": "Void eligible unpaid sales invoices with a documented reason.",
    "RECORD_INVOICE_PAYMENTS": "Record and review invoice payment transactions.",
    "VIEW_PURCHASES": "View purchase orders, goods receipts, and supplier returns.",
    "MANAGE_PURCHASES": "Create, update, submit, and cancel purchase orders.",
    "APPROVE_PURCHASES": "Approve submitted purchase orders.",
    "RECEIVE_PURCHASES": "Record supplier goods receipts and increase stock.",
    "RETURN_PURCHASES": "Create supplier return requests.",
    "APPROVE_PURCHASE_RETURNS": "Approve supplier returns and deduct returned stock.",
    "VIEW_AUDIT_LOGS": "View company-scoped audit events.",
}


class Command(BaseCommand):
    help = (
        "Ensure all permission codes used by StockFlowAI APIs exist. "
        "This command does not grant permissions to any role."
    )

    def handle(self, *args, **options):
        created_count = 0
        updated_count = 0

        for code, description in PERMISSION_CATALOG.items():
            permission = Permission.objects.using("default").filter(
                code=code
            ).order_by("id").first()

            if permission is None:
                Permission.objects.using("default").create(
                    code=code,
                    description=description,
                )
                created_count += 1
                self.stdout.write(self.style.SUCCESS(f"Created {code}"))
                continue

            if permission.description != description:
                permission.description = description
                permission.save(
                    using="default",
                    update_fields=["description"],
                )
                updated_count += 1
                self.stdout.write(self.style.SUCCESS(f"Updated {code}"))

        self.stdout.write(
            self.style.SUCCESS(
                f"Permission catalog synced: {created_count} created, "
                f"{updated_count} updated, "
                f"{len(PERMISSION_CATALOG) - created_count - updated_count} unchanged."
            )
        )
        self.stdout.write(
            self.style.WARNING(
                "No role grants were changed. Assign these permission codes "
                "to the appropriate roles in role_permissions."
            )
        )
