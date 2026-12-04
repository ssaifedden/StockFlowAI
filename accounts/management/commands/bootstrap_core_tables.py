from django.core.management.base import BaseCommand, CommandError
from django.db import connections, transaction

from accounts.models import Company, Permission, Role, RolePermission, User, UserRole


class Command(BaseCommand):
    help = (
        "Create missing externally-managed core reference tables without "
        "altering or deleting existing tables."
    )

    PRE_MIGRATE_MODELS = (Company, Role, Permission)
    POST_MIGRATE_MODELS = (UserRole, RolePermission)

    def add_arguments(self, parser):
        parser.add_argument(
            "--stage",
            required=True,
            choices=("pre-migrate", "post-migrate"),
            help=(
                "Run pre-migrate before Django migrations to create companies, "
                "roles, and permissions; run post-migrate after migrations to "
                "create user_roles and role_permissions."
            ),
        )
        parser.add_argument(
            "--database",
            default="default",
            help="Database alias to use (default: default).",
        )

    def handle(self, *args, **options):
        database = options["database"]
        stage = options["stage"]

        if database not in connections:
            raise CommandError(f"Unknown database alias: {database}")

        connection = connections[database]
        models = (
            self.PRE_MIGRATE_MODELS
            if stage == "pre-migrate"
            else self.POST_MIGRATE_MODELS
        )

        required_tables = (
            ()
            if stage == "pre-migrate"
            else (
                Company._meta.db_table,
                Role._meta.db_table,
                Permission._meta.db_table,
                User._meta.db_table,
            )
        )

        with transaction.atomic(using=database):
            existing_tables = set(connection.introspection.table_names())
            missing_prerequisites = set(required_tables) - existing_tables
            if missing_prerequisites:
                names = ", ".join(sorted(missing_prerequisites))
                raise CommandError(
                    "Cannot create post-migration role tables because these "
                    f"prerequisite tables are missing in database '{database}': "
                    f"{names}. Run the pre-migrate bootstrap and Django migrations first."
                )

            created = []
            skipped = []
            with connection.schema_editor() as schema_editor:
                for model in models:
                    table_name = model._meta.db_table
                    if table_name in existing_tables:
                        skipped.append(table_name)
                        continue

                    schema_editor.create_model(model)
                    created.append(table_name)
                    existing_tables.add(table_name)

        for table_name in created:
            self.stdout.write(self.style.SUCCESS(f"Created {table_name}"))
        for table_name in skipped:
            self.stdout.write(self.style.WARNING(f"Preserved existing table {table_name}"))

        self.stdout.write(
            self.style.SUCCESS(
                f"Core schema bootstrap complete on '{database}': "
                f"{len(created)} created, {len(skipped)} already existed."
            )
        )
