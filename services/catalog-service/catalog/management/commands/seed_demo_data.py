import json
import os
from decimal import Decimal
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from catalog.models import Category, Product

class Command(BaseCommand):
    help = "Idempotently seed Atlas Tech demo categories and products for an existing company."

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
        categories = {}
        for row in data["categories"]:
            obj, _ = Category.objects.update_or_create(
                company_id=cid, name=row["name"],
                defaults={"description": f"Demo category {row['code']}", "is_active": True})
            categories[row["code"]] = obj
        products = {}
        for row in data["products"]:
            category = categories[row["category"]]
            obj, _ = Product.objects.update_or_create(
                company_id=cid, sku=row["sku"],
                defaults={"category": category, "name": row["name"],
                    "purchase_price": Decimal(row["purchase_price"]),
                    "selling_price": Decimal(row["selling_price"]),
                    "unit": row.get("unit", "unit"), "is_active": True,
                    "description": "Atlas Tech deterministic demo product"})
            products[row["sku"]] = obj
        self.stdout.write(self.style.SUCCESS(
            f"Catalog seeded for company_id={cid}: {len(categories)} categories, {len(products)} products."))