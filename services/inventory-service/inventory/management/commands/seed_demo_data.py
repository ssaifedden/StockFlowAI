import json
from decimal import Decimal
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from inventory.models import Warehouse, StockBalance

class Command(BaseCommand):
    help = "Idempotently seed Atlas Tech warehouses and opening stock for an existing company."

    def add_arguments(self, parser):
        parser.add_argument("--company-id", type=int, required=True)
        parser.add_argument("--fixture", default="/app/demo/atlas-tech-demo.json")
        parser.add_argument("--product-map", required=True,
            help="JSON object mapping fixture SKUs to catalog-service product IDs.")

    @transaction.atomic
    def handle(self, *args, **opts):
        try:
            with open(opts["fixture"], encoding="utf-8") as f:
                data = json.load(f)
            product_ids = json.loads(opts["product_map"])
        except (OSError, json.JSONDecodeError) as exc:
            raise CommandError(f"Invalid fixture or product map: {exc}")
        cid = opts["company_id"]
        warehouses = {}
        for row in data["warehouses"]:
            obj, _ = Warehouse.objects.update_or_create(company_id=cid, name=row["name"], defaults={
                "address": row["address"], "is_default": row["is_default"], "is_active": True})
            warehouses[row["code"]] = obj
        main = warehouses["CASA-MAIN"]
        seeded = 0
        for row in data["products"]:
            if row["sku"] not in product_ids:
                raise CommandError(f"Missing product ID for SKU {row['sku']}")
            StockBalance.objects.update_or_create(company_id=cid, warehouse=main,
                product_id=int(product_ids[row["sku"]]), defaults={
                    "quantity": Decimal(row["initial_stock"]),
                    "minimum_stock": Decimal(row["minimum_stock"])})
            seeded += 1
        self.stdout.write(self.style.SUCCESS(
            f"Inventory seeded for company_id={cid}: {len(warehouses)} warehouses, {seeded} balances."))