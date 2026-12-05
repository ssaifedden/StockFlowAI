from django.core.management.base import BaseCommand, CommandError
from django.db import connections, transaction
from crm.models import Customer, Supplier

class Command(BaseCommand):
    help = "Explicitly import legacy CRM records, preserving primary keys."
    def add_arguments(self, parser):
        parser.add_argument("--source-alias", default="legacy_crm")
        parser.add_argument("--dry-run", action="store_true")
    def handle(self,*args,**options):
        alias=options["source_alias"]
        if alias not in connections: raise CommandError(f"Unknown source database alias: {alias}")
        with connections[alias].cursor() as c:
            c.execute("SELECT id, company_id, name, email, phone, address, ice, credit_limit, is_active, created_at, updated_at FROM customers ORDER BY id")
            customers=c.fetchall()
            c.execute("SELECT id, company_id, name, email, phone, address, ice, lead_time_days, is_active, created_at, updated_at FROM suppliers ORDER BY id")
            suppliers=c.fetchall()
        if options["dry_run"]:
            self.stdout.write(self.style.WARNING(f"Dry run: {len(customers)} customers and {len(suppliers)} suppliers would be imported.")); return
        with transaction.atomic():
            for r in customers:
                Customer.objects.update_or_create(id=r[0],defaults={"company_id":r[1],"name":r[2],"email":r[3],"phone":r[4],"address":r[5],"ice":r[6],"credit_limit":r[7],"is_active":r[8],"created_at":r[9],"updated_at":r[10]})
            for r in suppliers:
                Supplier.objects.update_or_create(id=r[0],defaults={"company_id":r[1],"name":r[2],"email":r[3],"phone":r[4],"address":r[5],"ice":r[6],"lead_time_days":r[7],"is_active":r[8],"created_at":r[9],"updated_at":r[10]})
        with connections["default"].cursor() as c:
            for table in ("customers","suppliers"):
                c.execute(f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), GREATEST(COALESCE((SELECT MAX(id) FROM {table}),1),1), EXISTS(SELECT 1 FROM {table}))")
        self.stdout.write(self.style.SUCCESS(f"Imported {len(customers)} customers and {len(suppliers)} suppliers."))
