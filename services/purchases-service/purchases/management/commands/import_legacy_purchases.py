from django.core.management.base import BaseCommand,CommandError
from django.db import connections,transaction
from purchases.models import PurchaseOrder,PurchaseOrderItem,GoodsReceipt,GoodsReceiptItem,SupplierReturn,SupplierReturnItem
MODELS=(PurchaseOrder,PurchaseOrderItem,GoodsReceipt,GoodsReceiptItem,SupplierReturn,SupplierReturnItem)
class Command(BaseCommand):
 help="Import legacy procurement records preserving primary keys and audit history."
 def add_arguments(self,parser):
  parser.add_argument("--source-alias",default="legacy_purchases")
  parser.add_argument("--dry-run",action="store_true")
 def handle(self,*args,**options):
  alias=options["source_alias"]
  if alias not in connections: raise CommandError(f"Unknown source database alias: {alias}. Configure LEGACY_PURCHASES_DB_*.")
  counts={}
  for model in MODELS:
   table=model._meta.db_table
   fields=list(model._meta.concrete_fields)
   columns=", ".join('"'+f.column.replace('"','""')+'"' for f in fields)
   with connections[alias].cursor() as cur:
    try: cur.execute(f'SELECT {columns} FROM "{table}" ORDER BY "{model._meta.pk.column}"')
    except Exception as exc: raise CommandError(f"Cannot read legacy table {table}: {exc}") from exc
    rows=cur.fetchall()
   counts[table]=len(rows)
   if options["dry_run"]: continue
   with transaction.atomic():
    for row in rows:
     values={field.attname:value for field,value in zip(fields,row)}
     pk=values.pop(model._meta.pk.attname)
     model.objects.update_or_create(pk=pk,defaults=values)
  if options["dry_run"]:
   self.stdout.write(self.style.WARNING("Dry run — no data written: "+", ".join(f"{k}={v}" for k,v in counts.items())))
   return
  with connections["default"].cursor() as cur:
   for model in MODELS:
    table=model._meta.db_table
    cur.execute(f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), GREATEST(COALESCE((SELECT MAX(id) FROM {table}),1),1), EXISTS(SELECT 1 FROM {table}))")
  self.stdout.write(self.style.SUCCESS("Imported legacy Purchases data: "+", ".join(f"{k}={v}" for k,v in counts.items())))
