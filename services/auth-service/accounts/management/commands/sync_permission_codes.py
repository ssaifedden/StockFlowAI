from django.core.management.base import BaseCommand
from django.db import transaction

from accounts.models import Permission, Role, RolePermission


PERMISSIONS = {
    "VIEW_PRODUCTS": "View product and category data.",
    "MANAGE_PRODUCTS": "Create, update, and delete product and category data.",
    "MANAGE_USERS": "Create and manage users and their role assignments.",
    "MANAGE_COMPANY": "Edit the company profile printed on invoices (address, ICE, IF, RC, bank details).",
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
    "VIEW_DOCUMENTS": "View company-scoped uploaded documents and download originals.",
    "MANAGE_DOCUMENTS": "Upload and archive company-scoped business documents.",
    "VIEW_AUDIT_LOGS": "View company-scoped audit events.",
}


class Command(BaseCommand):
    help = "Synchronize permission definitions; optionally grant all to ADMIN."

    def add_arguments(self, parser):
        parser.add_argument("--grant-admin", action="store_true")

    def handle(self, *args, **options):
        with transaction.atomic():
            for code, description in PERMISSIONS.items():
                Permission.objects.update_or_create(
                    code=code,
                    defaults={"description": description},
                )
            if options["grant_admin"]:
                admin_roles = Role.objects.filter(name__iexact="ADMIN")
                for role in admin_roles:
                    for permission in Permission.objects.all():
                        RolePermission.objects.get_or_create(role=role, permission=permission)
        self.stdout.write(self.style.SUCCESS(
            f"Permission catalog synchronized ({len(PERMISSIONS)} codes)."
        ))
