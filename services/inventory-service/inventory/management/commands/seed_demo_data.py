import base64
import json
from decimal import Decimal
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from inventory.models import Warehouse, StockBalance, StockOperation, StockMovement

class Command(BaseCommand):
    help = "Idempotently seed Atlas Tech warehouses and opening stock for an existing company."

    def add_arguments(self, parser):
        parser.add_argument("--company-id", type=int, required=True)
        parser.add_argument("--fixture", default="/app/demo/atlas-tech-demo.json")
        parser.add_argument("--product-map", default=None,
            help="JSON object mapping fixture SKUs to catalog-service product IDs.")
        parser.add_argument("--product-map-base64", default=None,
            help="Base64-encoded UTF-8 JSON map for safe command-line transport.")

    @transaction.atomic
    def handle(self, *args, **opts):
        try:
            with open(opts["fixture"], encoding="utf-8") as f:
                data = json.load(f)
            raw_map = opts.get("product_map_base64")
            if raw_map:
                product_ids = json.loads(base64.b64decode(raw_map).decode("utf-8"))
            elif opts.get("product_map"):
                product_ids = json.loads(opts["product_map"])
            else:
                raise ValueError("Provide --product-map-base64 or --product-map.")
        except (OSError, json.JSONDecodeError) as exc:
            raise CommandError(f"Invalid fixture or product map: {exc}")
        cid = opts["company_id"]
        warehouses = {}
        for row in data["warehouses"]:
            obj, _ = Warehouse.objects.update_or_create(company_id=cid, name=row["name"], defaults={
                "address": row["address"], "is_default": row["is_default"], "is_active": True})
            warehouses[row["code"]] = obj
        main = warehouses["CASA-MAIN"]
        operation, _ = StockOperation.objects.get_or_create(
            company_id=cid, idempotency_key="atlas-tech-demo-opening-stock-v1",
            defaults={"operation_type": StockOperation.OperationType.STOCK_IN,
                      "request_hash": "atlas-tech-demo-opening-stock-v1"})
        seeded = 0
        for row in data["products"]:
            if row["sku"] not in product_ids:
                raise CommandError(f"Missing product ID for SKU {row['sku']}")
            product_id = int(product_ids[row["sku"]])
            quantity = Decimal(row["initial_stock"])
            StockBalance.objects.update_or_create(company_id=cid, warehouse=main,
                product_id=product_id, defaults={
                    "quantity": quantity,
                    "minimum_stock": Decimal(row["minimum_stock"])})
            movement, _ = StockMovement.objects.get_or_create(
                operation=operation, warehouse=main, product_id=product_id,
                movement_type=StockMovement.MovementType.IN,
                defaults={"company_id": cid, "quantity": quantity,
                    "quantity_before": Decimal("0"), "quantity_after": quantity,
                    "reference": "ATLAS-DEMO-OPENING", "notes": "Demo opening stock"})
            if movement.quantity != quantity or movement.quantity_after != quantity:
                movement.quantity = quantity
                movement.quantity_after = quantity
                movement.save(update_fields=["quantity", "quantity_after"])
            seeded += 1
        self.stdout.write(self.style.SUCCESS(
            f"Inventory seeded for company_id={cid}: {len(warehouses)} warehouses, {seeded} balances."))