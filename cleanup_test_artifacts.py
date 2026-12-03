"""
StockFlowAI: targeted cleanup of confirmed test-only orphan records.

Run from the Django project root:
    python cleanup_test_artifacts.py          # dry-run; no changes
    python cleanup_test_artifacts.py --apply  # perform the validated cleanup

This script is deliberately limited to the exact IDs and relationships inspected
for this cleanup. It refuses to proceed if the database no longer matches them.
"""
import argparse
import os
import sys

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django
django.setup()

from django.apps import apps
from django.db import transaction


def model(app_label, model_name):
    return apps.get_model(app_label, model_name)


def rows(qs):
    return list(qs.values())


def require(condition, message):
    if not condition:
        raise RuntimeError("SAFETY CHECK FAILED: " + message)


def has_product_id_field(model_class):
    return any(
        getattr(field, "attname", None) == "product_id"
        or getattr(field, "name", None) == "product_id"
        for field in model_class._meta.get_fields()
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Actually delete the confirmed test records. Without this flag, dry-run only.",
    )
    args = parser.parse_args()

    Category = model("catalog", "Category")
    Product = model("catalog", "Product")
    StockBalance = model("inventory", "StockBalance")
    StockMovement = model("inventory", "StockMovement")
    StockOperation = model("inventory", "StockOperation")
    SalesOrder = model("sales", "SalesOrder")
    SalesOrderItem = model("sales", "SalesOrderItem")
    SalesInvoice = model("sales", "SalesInvoice")

    # Read-only preflight: verify exact targets and their dependencies.
    category3 = rows(Category.objects.using("catalog").filter(id=3))
    product3 = rows(Product.objects.using("catalog").filter(id=3))
    balance3 = rows(StockBalance.objects.using("inventory").filter(id=3))
    movement11 = rows(StockMovement.objects.using("inventory").filter(id=11))
    movement12 = rows(StockMovement.objects.using("inventory").filter(id=12))
    movement13 = rows(StockMovement.objects.using("inventory").filter(id=13))
    operation2 = rows(StockOperation.objects.using("inventory").filter(id=2))
    order1 = rows(SalesOrder.objects.using("sales").filter(id=1))
    order1_items = rows(SalesOrderItem.objects.using("sales").filter(order_id=1))
    order1_invoices = rows(SalesInvoice.objects.using("sales").filter(order_id=1))

    require(len(category3) == 1 and category3[0].get("company_id") == 2,
            "Category #3 is not the expected company-2 test category.")
    require(len(product3) == 1 and product3[0].get("company_id") == 2
            and product3[0].get("category_id") == 3,
            "Product #3 is not the expected company-2 test product/category.")
    require(len(balance3) == 1 and balance3[0].get("product_id") == 2,
            "StockBalance #3 is not the expected orphan balance for Product #2.")
    require(len(movement11) == 1 and movement11[0].get("product_id") == 2
            and movement11[0].get("operation_id") is None,
            "StockMovement #11 no longer matches the inspected orphan movement.")
    require(len(movement13) == 1 and movement13[0].get("product_id") == 2
            and movement13[0].get("operation_id") == 2,
            "StockMovement #13 no longer matches the inspected orphan movement.")
    require(len(operation2) == 1, "StockOperation #2 is missing.")
    require(len(movement12) == 1 and movement12[0].get("product_id") == 1
            and movement12[0].get("operation_id") == 2,
            "Expected valid Product #1 movement #12 was not found; refusing cleanup.")
    require(len(order1) == 1 and order1[0].get("status") == "DRAFT",
            "SalesOrder #1 is missing or is no longer DRAFT.")
    require(not order1_invoices, "SalesOrder #1 now has an invoice; refusing to delete it.")
    require({item.get("id") for item in order1_items} == {1, 2},
            "SalesOrder #1 items differ from the inspected test items.")

    # Scan every model in the relevant DBs, including ForeignKey attnames.
    known_product2_refs = {
        ("inventory", "StockBalance", 3),
        ("inventory", "StockMovement", 11),
        ("inventory", "StockMovement", 13),
        ("sales", "SalesOrderItem", 2),
    }
    found_product2_refs = set()
    for app_label in ("inventory", "sales", "purchases"):
        for model_class in apps.get_app_config(app_label).get_models():
            if not has_product_id_field(model_class):
                continue
            for object_id in model_class.objects.using(app_label).filter(
                product_id=2
            ).values_list("pk", flat=True):
                found_product2_refs.add((app_label, model_class.__name__, object_id))
    require(found_product2_refs == known_product2_refs,
            "Product #2 references changed. Found: "
            + repr(sorted(found_product2_refs))
            + "; expected: " + repr(sorted(known_product2_refs)))

    found_product3_refs = set()
    for app_label in ("inventory", "sales", "purchases"):
        for model_class in apps.get_app_config(app_label).get_models():
            if not has_product_id_field(model_class):
                continue
            for object_id in model_class.objects.using(app_label).filter(
                product_id=3
            ).values_list("pk", flat=True):
                found_product3_refs.add((app_label, model_class.__name__, object_id))
    require(not found_product3_refs,
            "Product #3 has references; refusing deletion: " + repr(found_product3_refs))

    print("\n=== VALIDATED CLEANUP PLAN ===")
    print("- sales: delete SalesOrder #1 (DRAFT, no invoice); its 2 items cascade.")
    print("- inventory: delete StockMovement #11 and #13, then StockBalance #3.")
    print("- inventory: KEEP StockOperation #2 and StockMovement #12 (Product #1).")
    print("- catalog: delete Product #3, then Category #3.")
    print("- Preserve all other records.")
    print("\nNo database changes have been made during preflight.")

    if not args.apply:
        print("\nDRY-RUN ONLY. To execute this exact cleanup, run:")
        print("python cleanup_test_artifacts.py --apply")
        return

    # Separate transactions per database alias; Django cannot make these atomic
    # across multiple database connections.
    with transaction.atomic(using="sales"):
        SalesOrder.objects.using("sales").filter(id=1).delete()

    with transaction.atomic(using="inventory"):
        StockMovement.objects.using("inventory").filter(id__in=[11, 13]).delete()
        StockBalance.objects.using("inventory").filter(id=3).delete()

    with transaction.atomic(using="catalog"):
        Product.objects.using("catalog").filter(id=3).delete()
        Category.objects.using("catalog").filter(id=3).delete()

    print("\nCLEANUP COMPLETED.")
    print("Next run: python manage.py audit_multidb_integrity")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("\nCLEANUP ABORTED:", exc, file=sys.stderr)
        sys.exit(1)
