from django.core.management.base import BaseCommand
from django.db import connections, transaction

from accounts.models import Role


DEFAULT_ROLES = {
    "ADMIN": "Company administrator with full company-level permissions.",
    "MANAGER": "Operational manager with permissions explicitly granted by an administrator.",
    "EMPLOYEE": "Standard employee with limited permissions explicitly granted by an administrator.",
}


class Command(BaseCommand):
    help = (
        "Create missing StockFlowAI default roles. Existing roles and grants "
        "are preserved; no permissions are assigned automatically."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--database",
            default="default",
            help="Database alias to use (default: default).",
        )

    def handle(self, *args, **options):
        database = options["database"]
        if database not in connections:
            from django.core.management.base import CommandError
            raise CommandError(f"Unknown database alias: {database}")

        created = []
        preserved = []
        with transaction.atomic(using=database):
            manager = Role.objects.using(database)
            for name, description in DEFAULT_ROLES.items():
                existing = manager.filter(name__iexact=name).order_by("id").first()
                if existing:
                    preserved.append(name)
                    continue
                manager.create(name=name, description=description)
                created.append(name)

        for name in created:
            self.stdout.write(self.style.SUCCESS(f"Created role {name}"))
        for name in preserved:
            self.stdout.write(self.style.WARNING(f"Preserved existing role {name}"))

        self.stdout.write(
            self.style.SUCCESS(
                f"Role catalogue synchronized on '{database}': "
                f"{len(created)} created, {len(preserved)} preserved. "
                "No permissions were granted."
            )
        )
