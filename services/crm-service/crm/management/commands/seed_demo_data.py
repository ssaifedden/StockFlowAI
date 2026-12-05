import json
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from crm.models import Customer, Supplier

class Command(BaseCommand):
    help = "Idempotently seed Atlas Tech demo customers and suppliers for an existing company."

    def add_arguments(self, parser):
        parser.add_argument("--company-id", type=int, required=True)
        parser.add_argument("--fixture", default="/app/demo/atlas-tech-demo.json")

    @transaction.atomic
    def handle(self, *args, **opts):
        try:
            with open(opts["fixture"], encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, json.JSONDecodeError) as exc:
            raise CommandError(f"Cannot read demo fixture: {exc}")
        cid = opts["company_id"]
        for row in data["customers"]:
            Customer.objects.update_or_create(company_id=cid, email=row["email"], defaults={
                "name": row["name"], "phone": row["phone"], "address": row["address"],
                "ice": row["ice"], "credit_limit": row["credit_limit"], "is_active": True})
        for row in data["suppliers"]:
            Supplier.objects.update_or_create(company_id=cid, email=row["email"], defaults={
                "name": row["name"], "phone": row["phone"], "address": row["address"],
                "ice": row["ice"], "lead_time_days": row["lead_time_days"], "is_active": True})
        self.stdout.write(self.style.SUCCESS(
            f"CRM seeded for company_id={cid}: {len(data['customers'])} customers, {len(data['suppliers'])} suppliers."))