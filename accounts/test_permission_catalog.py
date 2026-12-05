from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase

from .management.commands.sync_permission_codes import (
    Command,
    PERMISSION_CATALOG,
)


class PermissionCatalogCompletenessTests(SimpleTestCase):
    def test_every_protected_backend_domain_has_permission_codes(self):
        required_codes = {
            "MANAGE_USERS",
            "VIEW_PRODUCTS",
            "MANAGE_PRODUCTS",
            "VIEW_STOCK",
            "MANAGE_STOCK",
            "MANAGE_WAREHOUSES",
            "VIEW_CUSTOMERS",
            "MANAGE_CUSTOMERS",
            "VIEW_SUPPLIERS",
            "MANAGE_SUPPLIERS",
            "VIEW_SALES",
            "MANAGE_SALES",
            "VIEW_INVOICES",
            "MANAGE_INVOICES",
            "VOID_INVOICES",
            "RECORD_INVOICE_PAYMENTS",
            "VIEW_PURCHASES",
            "MANAGE_PURCHASES",
            "APPROVE_PURCHASES",
            "RECEIVE_PURCHASES",
            "RETURN_PURCHASES",
            "APPROVE_PURCHASE_RETURNS",
            "VIEW_REPORTS",
            "VIEW_AUDIT_LOGS",
        }
        self.assertEqual(required_codes - set(PERMISSION_CATALOG), set())

    @patch("accounts.management.commands.sync_permission_codes.RolePermission.objects")
    @patch("accounts.management.commands.sync_permission_codes.Role.objects")
    @patch("accounts.management.commands.sync_permission_codes.Permission.objects")
    @patch("accounts.management.commands.sync_permission_codes.transaction.atomic")
    def test_grant_admin_is_opt_in_and_preserves_existing_grants(
        self, atomic, permission_objects, role_objects, role_permission_objects
    ):
        permission_objects.using.return_value.filter.return_value.order_by.return_value.first.return_value = None
        permission_objects.using.return_value.create.side_effect = (
            lambda code, description: MagicMock(pk=len(getattr(self, "_created", [])) + 1)
        )
        admin_role = MagicMock(pk=1)
        role_objects.using.return_value.filter.return_value = [admin_role]
        role_permission_objects.using.return_value.get_or_create.return_value = (MagicMock(), False)

        command = Command()
        command.stdout = MagicMock()
        command.style.SUCCESS = lambda value: value
        command.style.WARNING = lambda value: value
        command.handle(grant_admin=False)

        role_permission_objects.using.return_value.get_or_create.assert_not_called()

        # Explicit opt-in creates only missing grants; existing grants remain unchanged.
        role_permission_objects.using.return_value.get_or_create.return_value = (MagicMock(), True)
        command.handle(grant_admin=True)
        self.assertEqual(
            role_permission_objects.using.return_value.get_or_create.call_count,
            len(PERMISSION_CATALOG),
        )

    def test_all_permission_codes_referenced_by_api_views_are_catalogued(self):
        import ast
        import re
        from pathlib import Path

        project_root = Path(__file__).resolve().parent.parent
        source_files = list(project_root.glob("*/views.py")) + [
            project_root / "reports" / "permissions.py"
        ]
        code_pattern = re.compile(
            r"^(?:VIEW|MANAGE|APPROVE|RECEIVE|RETURN|VOID|RECORD)_[A-Z0-9_]+$"
        )
        referenced_codes = set()

        for source_file in source_files:
            if not source_file.exists():
                continue
            tree = ast.parse(source_file.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    if code_pattern.fullmatch(node.value):
                        referenced_codes.add(node.value)

        missing_codes = referenced_codes - set(PERMISSION_CATALOG)
        self.assertEqual(
            missing_codes,
            set(),
            msg=(
                "API views reference permission codes missing from "
                f"PERMISSION_CATALOG: {sorted(missing_codes)}"
            ),
        )
