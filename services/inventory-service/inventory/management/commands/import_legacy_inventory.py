from django.core.management.base import BaseCommand, CommandError
from django.db import connections, transaction
from inventory.models import Warehouse, StockBalance, StockOperation, StockMovement, StockTransfer, StockTransferItem, StockCount, StockCountItem

IMPORT_ORDER = [Warehouse, StockOperation, StockBalance, StockTransfer, StockMovement, StockTransferItem, StockCount, StockCountItem]

class Command(BaseCommand):
    help = "Import legacy inventory records into the isolated Inventory database."
    def add_arguments(self, parser):
        parser.add_argument("--source-alias", default="legacy_inventory")
        parser.add_argument("--dry-run", action="store_true")
    def handle(self, *args, **options):
        alias=options["source_alias"]
        if alias not in connections: raise CommandError(f"Unknown source database alias: {alias}")
        counts={}
        with connections[alias].cursor() as cursor:
            for model in IMPORT_ORDER:
                table=model._meta.db_table
                columns=[field.column for field in model._meta.concrete_fields]
                cursor.execute(f'SELECT {", ".join(chr(34)+c+chr(34) for c in columns)} FROM "{table}" ORDER BY "{model._meta.pk.column}"')
                rows=cursor.fetchall()
                counts[table]=len(rows)
                if options["dry_run"]: continue
                field_names=[field.attname for field in model._meta.concrete_fields]
                with transaction.atomic():
                    for row in rows:
                        values=dict(zip(field_names,row))
                        pk=values.pop(model._meta.pk.attname)
                        model.objects.update_or_create(pk=pk,defaults=values)
        if options["dry_run"]:
            self.stdout.write(self.style.WARNING("Dry run — no rows written: "+", ".join(f"{k}={v}" for k,v in counts.items())))
            return
        with connections["default"].cursor() as cursor:
            for model in IMPORT_ORDER:
                table=model._meta.db_table
                cursor.execute(f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), GREATEST(COALESCE((SELECT MAX(id) FROM {table}),1),1), EXISTS(SELECT 1 FROM {table}))")
        self.stdout.write(self.style.SUCCESS("Imported legacy Inventory rows: "+", ".join(f"{k}={v}" for k,v in counts.items())))
