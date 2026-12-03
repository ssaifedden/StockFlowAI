from django.test import SimpleTestCase

from .management.commands.sync_permission_codes import PERMISSION_CATALOG


class PermissionCatalogCompletenessTests(SimpleTestCase):
    def test_every_protected_backend_domain_has_permission_codes(self):
        required_codes = {
            # Accounts and catalogue
            "MANAGE_USERS",
            "VIEW_PRODUCTS",
            "MANAGE_PRODUCTS",
            # Inventory and CRM
            "VIEW_STOCK",
            "MANAGE_STOCK",
            "MANAGE_WAREHOUSES",
            "VIEW_CUSTOMERS",
            "MANAGE_CUSTOMERS",
            "VIEW_SUPPLIERS",
            "MANAGE_SUPPLIERS",
            # Sales and invoicing
            "VIEW_SALES",
            "MANAGE_SALES",
            "VIEW_INVOICES",
            "MANAGE_INVOICES",
            "VOID_INVOICES",
            "RECORD_INVOICE_PAYMENTS",
            # Procurement lifecycle
            "VIEW_PURCHASES",
            "MANAGE_PURCHASES",
            "APPROVE_PURCHASES",
            "RECEIVE_PURCHASES",
            "RETURN_PURCHASES",
            "APPROVE_PURCHASE_RETURNS",
            # Audit trail
            "VIEW_AUDIT_LOGS",
        }

        self.assertEqual(required_codes - set(PERMISSION_CATALOG), set())
