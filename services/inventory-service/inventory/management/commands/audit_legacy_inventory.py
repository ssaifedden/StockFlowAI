from django.core.management.base import BaseCommand, CommandError
from django.db import connections

from inventory.models import Warehouse, StockOperation, StockBalance, StockMovement, StockTransfer, StockTransferItem, StockCount, StockCountItem

MODELS = (Warehouse, StockOperation, StockBalance, StockMovement, StockTransfer, StockTransferItem, StockCount, StockCountItem,)


class Command(BaseCommand):
    help = "Read-only exact comparison of legacy Inventory rows with imported service records."

    def add_arguments(self, parser):
        parser.add_argument("--source-alias", default="legacy_inventory")
        parser.add_argument("--sample-limit", type=int, default=20)

    def handle(self, *args, **options):
        alias = options["source_alias"]
        sample_limit = options["sample_limit"]
        if alias not in connections:
            raise CommandError(
                f"Unknown source database alias: {alias}. Configure the matching LEGACY_*_DB_* variables."
            )
        if sample_limit < 0 or sample_limit > 500:
            raise CommandError("--sample-limit must be between 0 and 500.")

        overall_ok = True
        for model in MODELS:
            fields = list(model._meta.concrete_fields)
            columns = [field.column for field in fields]
            names = [field.attname for field in fields]
            quoted = ", ".join('"' + column.replace('"', '""') + '"' for column in columns)
            table = model._meta.db_table
            try:
                with connections[alias].cursor() as cursor:
                    cursor.execute(
                        f'SELECT {quoted} FROM "{table}" ORDER BY "{model._meta.pk.column}"'
                    )
                    source_rows = {row[0]: tuple(row) for row in cursor.fetchall()}
            except Exception as exc:
                raise CommandError(
                    f"Cannot read legacy table {table}; verify schema and read-only access."
                ) from exc

            target_rows = {
                row[0]: tuple(row)
                for row in model.objects.order_by(model._meta.pk.name).values_list(*names)
            }
            source_ids, target_ids = set(source_rows), set(target_rows)
            missing = sorted(source_ids - target_ids)
            extra = sorted(target_ids - source_ids)
            mismatched = sorted(
                pk for pk in source_ids & target_ids if source_rows[pk] != target_rows[pk]
            )
            ok = not (missing or extra or mismatched)
            overall_ok = overall_ok and ok
            self.stdout.write(
                f'{"PASS" if ok else "FAIL"} {table}: source={len(source_rows)}, '
                f"target={len(target_rows)}, missing={len(missing)}, "
                f"extra={len(extra)}, mismatched={len(mismatched)}"
            )
            if sample_limit:
                for label, ids in (
                    ("missing target IDs", missing),
                    ("extra target IDs", extra),
                    ("mismatched IDs", mismatched),
                ):
                    if ids:
                        self.stdout.write(f"  {label}: {ids[:sample_limit]}")

        if not overall_ok:
            raise CommandError(
                "Inventory reconciliation failed. Keep the legacy route active."
            )
        self.stdout.write(self.style.SUCCESS(
            "Inventory reconciliation passed: all source rows match."
        ))
