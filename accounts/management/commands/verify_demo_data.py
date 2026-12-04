from django.core.management.base import BaseCommand, CommandError

from accounts.models import Company
from catalog.models import Category, Product
from crm.models import Customer, Supplier
from inventory.models import StockBalance, StockOperation
from purchases.models import PurchaseOrder
from sales.models import SalesOrder


class Command(BaseCommand):
    help = "Read-only verification of the StockFlowAI DEMO dataset for one company."

    EXPECTED_SKUS = (
        "DEMO-LAP-001", "DEMO-MON-001", "DEMO-KEY-001", "DEMO-MOU-001",
        "DEMO-USB-001", "DEMO-ROU-001", "DEMO-SWI-001", "DEMO-PAP-001",
    )
    EXPECTED_CATEGORIES = (
        "DEMO Electronics", "DEMO Office", "DEMO Networking", "DEMO Accessories",
    )
    EXPECTED_CUSTOMERS = (
        "DEMO Atlas SARL", "DEMO Rif Distribution", "DEMO Casa Tech",
        "DEMO Maghreb Services", "DEMO North Office",
    )
    EXPECTED_SUPPLIERS = (
        "DEMO Tech Supplier", "DEMO Office Wholesale",
        "DEMO Network Import", "DEMO General Trading",
    )
    CONFIRMED_ORDERS = ("DEMO-SO-001", "DEMO-SO-002")
    DRAFT_ORDERS = ("DEMO-SO-003", "DEMO-SO-004")
    DRAFT_PURCHASES = ("DEMO-PO-001", "DEMO-PO-002")

    def add_arguments(self, parser):
        parser.add_argument("--company-id", type=int, required=True)

    def handle(self, *args, **opts):
        company_id = opts["company_id"]
        company = Company.objects.using("default").filter(pk=company_id).first()
        if company is None:
            raise CommandError(f"Company id={company_id} does not exist.")

        checks = []
        def check(label, passed, detail=""):
            checks.append((label, bool(passed), detail))

        def missing(model, alias, field, expected):
            actual = set(model.objects.using(alias).filter(
                company_id=company_id, **{f"{field}__in": expected}
            ).values_list(field, flat=True))
            return sorted(set(expected) - actual)

        missing_categories = missing(Category, "catalog", "name", self.EXPECTED_CATEGORIES)
        missing_skus = missing(Product, "catalog", "sku", self.EXPECTED_SKUS)
        missing_customers = missing(Customer, "crm", "name", self.EXPECTED_CUSTOMERS)
        missing_suppliers = missing(Supplier, "crm", "name", self.EXPECTED_SUPPLIERS)
        check("Categories", not missing_categories, f"missing={missing_categories}")
        check("Products", not missing_skus, f"missing={missing_skus}")
        check("Customers", not missing_customers, f"missing={missing_customers}")
        check("Suppliers", not missing_suppliers, f"missing={missing_suppliers}")

        confirmed = list(SalesOrder.objects.using("sales").filter(
            company_id=company_id, order_number__in=self.CONFIRMED_ORDERS
        ).values_list("order_number", "status"))
        confirmed_map = dict(confirmed)
        check(
            "Confirmed sales orders",
            all(confirmed_map.get(number) == SalesOrder.Status.CONFIRMED
                for number in self.CONFIRMED_ORDERS),
            f"actual={confirmed_map}",
        )

        drafts = list(SalesOrder.objects.using("sales").filter(
            company_id=company_id, order_number__in=self.DRAFT_ORDERS
        ).values_list("order_number", "status"))
        draft_map = dict(drafts)
        check(
            "Draft sales orders",
            all(draft_map.get(number) == SalesOrder.Status.DRAFT
                for number in self.DRAFT_ORDERS),
            f"actual={draft_map}",
        )

        purchases = list(PurchaseOrder.objects.using("purchases").filter(
            company_id=company_id, order_number__in=self.DRAFT_PURCHASES
        ).values_list("order_number", "status"))
        purchase_map = dict(purchases)
        check(
            "Draft purchase orders",
            all(purchase_map.get(number) == PurchaseOrder.Status.DRAFT
                for number in self.DRAFT_PURCHASES),
            f"actual={purchase_map}",
        )

        default_warehouse = __import__(
            "inventory.models", fromlist=["Warehouse"]
        ).Warehouse.objects.using("inventory").filter(
            company_id=company_id, is_active=True, is_default=True
        ).first()
        check("Active default warehouse", default_warehouse is not None)

        if default_warehouse:
            product_ids = set(Product.objects.using("catalog").filter(
                company_id=company_id, sku__in=self.EXPECTED_SKUS
            ).values_list("id", flat=True))
            balanced_ids = set(StockBalance.objects.using("inventory").filter(
                company_id=company_id, warehouse_id=default_warehouse.id,
                product_id__in=product_ids,
            ).values_list("product_id", flat=True))
            missing_balances = sorted(product_ids - balanced_ids)
            check("Default warehouse stock balances", not missing_balances,
                  f"missing_product_ids={missing_balances}")

        for number in self.CONFIRMED_ORDERS:
            order = SalesOrder.objects.using("sales").filter(
                company_id=company_id, order_number=number
            ).first()
            operation = None
            if order:
                operation = StockOperation.objects.using("inventory").filter(
                    company_id=company_id,
                    idempotency_key=f"sales-order-{order.pk}-confirm-v1",
                    operation_type=StockOperation.OperationType.STOCK_OUT,
                ).exists()
            check(f"Inventory deduction for {number}", operation is True)

        failures = 0
        self.stdout.write(self.style.MIGRATE_HEADING(
            f"StockFlowAI demo data verification — {company.name} (company {company_id})"
        ))
        self.stdout.write("Mode: READ ONLY — no inserts, updates, or deletes.")
        for label, passed, detail in checks:
            if passed:
                self.stdout.write(self.style.SUCCESS(f"PASS {label}"))
            else:
                failures += 1
                self.stdout.write(self.style.ERROR(f"FAIL {label} {detail}"))

        self.stdout.write(f"\nResult: {len(checks) - failures}/{len(checks)} checks passed.")
        if failures:
            raise CommandError("Demo dataset is incomplete or inconsistent; see failed checks above.")
        self.stdout.write(self.style.SUCCESS("Demo dataset is ready for frontend and workflow testing."))
