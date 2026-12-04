from django.core.management.base import BaseCommand
from django.db import transaction

from accounts.models import Role


DEFAULT_ROLES = {
    "ADMIN": "Full company administration.",
    "MANAGER": "Operational management permissions.",
    "EMPLOYEE": "Standard employee access.",
}


class Command(BaseCommand):
    help = "Create missing default roles without overwriting existing roles."

    def handle(self, *args, **options):
        created = 0
        with transaction.atomic():
            for name, description in DEFAULT_ROLES.items():
                _, was_created = Role.objects.get_or_create(
                    name=name,
                    defaults={"description": description},
                )
                created += int(was_created)
        self.stdout.write(self.style.SUCCESS(
            f"Default roles synchronized. {created} role(s) created; existing roles preserved."
        ))
