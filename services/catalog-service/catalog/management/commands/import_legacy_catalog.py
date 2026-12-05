import os
from django.core.management.base import BaseCommand, CommandError
from django.db import connections, transaction
from catalog.models import Category, Product

class Command(BaseCommand):
    help = "Explicitly import legacy Catalog records while preserving primary keys."

    def add_arguments(self, parser):
        parser.add_argument("--source-alias", default="legacy_catalog")
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        alias = options["source_alias"]
        if alias not in connections:
            raise CommandError(f"Unknown source database alias: {alias}")
        source = connections[alias]
        with source.cursor() as cursor:
            cursor.execute("SELECT id, company_id, name, description, is_active, created_at, updated_at FROM categories ORDER BY id")
            categories = cursor.fetchall()
            cursor.execute("SELECT id, company_id, category_id, name, sku, barcode, description, purchase_price, selling_price, unit, is_active, created_at, updated_at FROM products ORDER BY id")
            products = cursor.fetchall()
        if options["dry_run"]:
            self.stdout.write(self.style.WARNING(f"Dry run: {len(categories)} categories and {len(products)} products would be imported."))
            return
        with transaction.atomic():
            for row in categories:
                Category.objects.update_or_create(id=row[0], defaults={
                    "company_id": row[1], "name": row[2], "description": row[3] or "",
                    "is_active": row[4], "created_at": row[5], "updated_at": row[6],
                })
            for row in products:
                Product.objects.update_or_create(id=row[0], defaults={
                    "company_id": row[1], "category_id": row[2], "name": row[3], "sku": row[4],
                    "barcode": row[5], "description": row[6] or "", "purchase_price": row[7],
                    "selling_price": row[8], "unit": row[9], "is_active": row[10],
                    "created_at": row[11], "updated_at": row[12],
                })
        with connections["default"].cursor() as cursor:
            cursor.execute("SELECT setval(pg_get_serial_sequence('categories', 'id'), GREATEST(COALESCE((SELECT MAX(id) FROM categories), 1), 1), EXISTS(SELECT 1 FROM categories))")
            cursor.execute("SELECT setval(pg_get_serial_sequence('products', 'id'), GREATEST(COALESCE((SELECT MAX(id) FROM products), 1), 1), EXISTS(SELECT 1 FROM products))")
        self.stdout.write(self.style.SUCCESS(f"Imported {len(categories)} categories and {len(products)} products."))
