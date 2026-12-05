from django.core.management.base import BaseCommand, CommandError
from django.core.management.color import no_style
from django.db import connections, transaction

from accounts.models import Company, Permission, Role, RolePermission, User, UserRole


QUERIES = {
    "companies": "SELECT id, name, email, phone, address, ice, created_at FROM companies ORDER BY id",
    "users": "SELECT id, company_id, email, password, full_name, is_active, is_staff, date_joined, last_login FROM auth_users ORDER BY id",
    "roles": "SELECT id, name, description FROM roles ORDER BY id",
    "permissions": "SELECT id, code, description FROM permissions ORDER BY id",
    "user_roles": "SELECT user_id, role_id, assigned_at FROM user_roles ORDER BY user_id, role_id",
    "role_permissions": "SELECT role_id, permission_id FROM role_permissions ORDER BY role_id, permission_id",
}


def fetch_rows(alias, sql):
    with connections[alias].cursor() as cursor:
        cursor.execute(sql)
        columns = [column[0] for column in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]


class Command(BaseCommand):
    help = (
        "Copy legacy auth identity and RBAC records into this service's database. "
        "The source connection is configured as read-only."
    )

    def add_arguments(self, parser):
        parser.add_argument("--source-alias", default="legacy_auth")
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        source_alias = options["source_alias"]
        if source_alias not in connections.databases:
            raise CommandError(
                "Legacy source connection is not configured. Set LEGACY_AUTH_DB_* "
                "environment variables before running this command."
            )

        try:
            source = {
                name: fetch_rows(source_alias, sql)
                for name, sql in QUERIES.items()
            }
        except Exception as exc:
            raise CommandError(
                "Could not read the legacy auth schema. Confirm that all expected "
                "tables/columns exist and the source credentials are read-only."
            ) from exc

        counts = {name: len(rows) for name, rows in source.items()}
        self.stdout.write("Legacy source records: " + ", ".join(
            f"{name}={count}" for name, count in counts.items()
        ))
        if options["dry_run"]:
            self.stdout.write(self.style.WARNING("Dry run: no target records were changed."))
            return

        # The source is read-only. All writes are confined to this service's default DB.
        with transaction.atomic(using="default"):
            for row in source["companies"]:
                Company.objects.update_or_create(
                    id=row["id"],
                    defaults={key: row[key] for key in (
                        "name", "email", "phone", "address", "ice", "created_at"
                    )},
                )

            for row in source["roles"]:
                Role.objects.update_or_create(
                    id=row["id"],
                    defaults={"name": row["name"], "description": row["description"]},
                )

            for row in source["permissions"]:
                Permission.objects.update_or_create(
                    id=row["id"],
                    defaults={"code": row["code"], "description": row["description"]},
                )

            for row in source["users"]:
                User.objects.update_or_create(
                    id=row["id"],
                    defaults={
                        "company_id": row["company_id"],
                        "email": row["email"],
                        # Preserve the existing Django password hash. Never re-hash it.
                        "password": row["password"],
                        "full_name": row["full_name"],
                        "is_active": row["is_active"],
                        "is_staff": row["is_staff"],
                        "date_joined": row["date_joined"],
                        "last_login": row["last_login"],
                    },
                )

            for row in source["user_roles"]:
                UserRole.objects.update_or_create(
                    user_id=row["user_id"],
                    role_id=row["role_id"],
                    defaults={"assigned_at": row["assigned_at"]},
                )

            for row in source["role_permissions"]:
                RolePermission.objects.get_or_create(
                    role_id=row["role_id"],
                    permission_id=row["permission_id"],
                )

            # Explicitly imported primary keys must advance PostgreSQL sequences.
            statements = connections["default"].ops.sequence_reset_sql(
                no_style(), [Company, User, Role, Permission]
            )
            with connections["default"].cursor() as cursor:
                for statement in statements:
                    cursor.execute(statement)

        self.stdout.write(self.style.SUCCESS(
            "Legacy auth data imported. Existing password hashes were preserved. "
            "DRF tokens were intentionally not copied; users must sign in again."
        ))
