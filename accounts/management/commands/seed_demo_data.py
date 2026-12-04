from datetime import timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from accounts.models import Company
from catalog.models import Category, Product
from crm.models import Customer, Supplier
from inventory.models import StockBalance, Warehouse
from inventory.services import stock_out_many
from purchases.models import PurchaseOrder, PurchaseOrderItem
from sales.models import SalesOrder, SalesOrderItem


class Command(BaseCommand):
    help = "Create idempotent DEMO records for one company without deleting or overwriting existing data."

    def add_arguments(self, parser):
        parser.add_argument("--company-id", type=int, required=True)
        parser.add_argument("--apply", action="store_true", help="Persist changes; otherwise perform a dry run.")

    def handle(self, *args, **opts):
        cid = opts["company_id"]
        company = Company.objects.using("default").filter(pk=cid).first()
        if company is None:
            raise CommandError(f"Company id={cid} does not exist.")
        if not opts["apply"]:
            self.stdout.write(self.style.WARNING("DRY RUN — no data changed."))
            self.stdout.write(f"Target company: {company.name} ({cid}). Planned: categories, products, customers, suppliers, warehouses, stock, 2 draft purchases, 4 sales orders (2 confirmed, 2 draft).")
            self.stdout.write("Run again with --apply to persist.")
            return

        today = timezone.localdate()
        counts = {}
        def count(key, made):
            counts[key] = counts.get(key, 0) + int(made)

        category_specs = [
            ("DEMO Electronics", "Demo electronics"),
            ("DEMO Office", "Demo office supplies"),
            ("DEMO Networking", "Demo networking"),
            ("DEMO Accessories", "Demo accessories"),
        ]
        categories = {}
        for name, desc in category_specs:
            obj, made = Category.objects.using("catalog").get_or_create(
                company_id=cid, name=name,
                defaults={"description": desc, "is_active": True},
            )
            categories[name] = obj
            count("categories", made)

        specs = [
            ("DEMO-LAP-001", "Business Laptop 15", "DEMO Electronics", "6500", "7990"),
            ("DEMO-MON-001", "LED Monitor 24", "DEMO Electronics", "950", "1290"),
            ("DEMO-KEY-001", "Mechanical Keyboard", "DEMO Accessories", "220", "349"),
            ("DEMO-MOU-001", "Wireless Mouse", "DEMO Accessories", "85", "149"),
            ("DEMO-USB-001", "USB-C Hub 7-in-1", "DEMO Accessories", "180", "279"),
            ("DEMO-ROU-001", "Gigabit Router", "DEMO Networking", "420", "599"),
            ("DEMO-SWI-001", "8-Port Network Switch", "DEMO Networking", "310", "449"),
            ("DEMO-PAP-001", "A4 Paper Box", "DEMO Office", "42", "59"),
        ]
        products = {}
        for sku, name, cat, cost, price in specs:
            p, made = Product.objects.using("catalog").get_or_create(
                company_id=cid, sku=sku,
                defaults={"category": categories[cat], "name": name,
                          "description": "StockFlowAI demo product",
                          "purchase_price": Decimal(cost), "selling_price": Decimal(price),
                          "unit": "unit", "is_active": True},
            )
            if p.category_id != categories[cat].id:
                raise CommandError(f"{sku} exists under a different category; refusing to modify it.")
            products[sku] = p
            count("products", made)

        customers = []
        for name, slug in [
            ("DEMO Atlas SARL", "atlas"), ("DEMO Rif Distribution", "rif"),
            ("DEMO Casa Tech", "casatech"), ("DEMO Maghreb Services", "maghreb"),
            ("DEMO North Office", "northoffice"),
        ]:
            obj, made = Customer.objects.using("crm").get_or_create(
                company_id=cid, name=name,
                defaults={"email": f"{slug}@demo.stockflow.local", "phone": "+212600000000",
                          "address": "Demo address, Morocco", "credit_limit": Decimal("25000"),
                          "is_active": True},
            )
            customers.append(obj)
            count("customers", made)

        suppliers = []
        for name, slug in [
            ("DEMO Tech Supplier", "techsupplier"), ("DEMO Office Wholesale", "officewholesale"),
            ("DEMO Network Import", "networkimport"), ("DEMO General Trading", "generaltrading"),
        ]:
            obj, made = Supplier.objects.using("crm").get_or_create(
                company_id=cid, name=name,
                defaults={"email": f"{slug}@demo.stockflow.local", "phone": "+212611111111",
                          "address": "Demo supplier address, Morocco", "lead_time_days": 5,
                          "is_active": True},
            )
            suppliers.append(obj)
            count("suppliers", made)

        # Resolve/create a default warehouse before writing stock or orders.
        default_wh = Warehouse.objects.using("inventory").filter(
            company_id=cid, is_active=True, is_default=True
        ).first()
        if default_wh is None:
            default_wh, made = Warehouse.objects.using("inventory").get_or_create(
                company_id=cid,
                name="DEMO Main Warehouse",
                defaults={
                    "address": "Demo warehouse, Morocco",
                    "is_default": True,
                    "is_active": True,
                },
            )
            if not default_wh.is_active or not default_wh.is_default:
                raise CommandError(
                    "DEMO Main Warehouse already exists but is not the active default; "
                    "refusing to change an existing warehouse."
                )
            count("warehouses", made)

        warehouses = list(
            Warehouse.objects.using("inventory").filter(
                company_id=cid, is_active=True
            ).order_by("-is_default", "id")[:2]
        )
        if default_wh.pk not in {warehouse.pk for warehouse in warehouses}:
            warehouses = [default_wh, *warehouses[:1]]
        if len(warehouses) == 1:
            secondary, made = Warehouse.objects.using("inventory").get_or_create(
                company_id=cid,
                name="DEMO Secondary Warehouse",
                defaults={
                    "address": "Demo secondary warehouse, Morocco",
                    "is_default": False,
                    "is_active": True,
                },
            )
            warehouses.append(secondary)
            count("warehouses", made)

        for p in products.values():
            for w in warehouses:
                _, made = StockBalance.objects.using("inventory").get_or_create(
                    company_id=cid, warehouse=w, product_id=p.id,
                    defaults={"quantity": Decimal("100.000") if w.id == default_wh.id else Decimal("25.000"),
                              "minimum_stock": Decimal("10.000")})
                count("stock_balances", made)

        purchase_specs = [
            ("DEMO-PO-001", suppliers[0], [("DEMO-LAP-001", 3), ("DEMO-MON-001", 5)]),
            ("DEMO-PO-002", suppliers[1], [("DEMO-PAP-001", 20), ("DEMO-KEY-001", 8)]),
        ]
        for number, supplier, lines in purchase_specs:
            po, made = PurchaseOrder.objects.using("purchases").get_or_create(
                company_id=cid, order_number=number,
                defaults={"supplier_id": supplier.id, "status": PurchaseOrder.Status.DRAFT,
                          "order_date": today, "expected_delivery_date": today + timedelta(days=7),
                          "currency": "MAD", "notes": "DEMO DATA — draft for workflow testing"})
            if po.supplier_id != supplier.id:
                raise CommandError(f"{number} already exists with a different supplier; refusing to reuse it.")
            expected_lines = {(products[sku].id, Decimal(qty)) for sku, qty in lines}
            if made:
                rows, subtotal = [], Decimal("0.00")
                for sku, qty in lines:
                    p = products[sku]
                    line = (p.purchase_price * qty).quantize(Decimal("0.01"))
                    subtotal += line
                    rows.append(PurchaseOrderItem(order=po, product_id=p.id, product_name=p.name,
                        sku=p.sku, quantity=Decimal(qty), received_quantity=Decimal("0"),
                        unit_cost=p.purchase_price, subtotal=line))
                po.subtotal = po.total = subtotal
                po.save(using="purchases", update_fields=["subtotal", "total", "updated_at"])
                PurchaseOrderItem.objects.using("purchases").bulk_create(rows)
            else:
                actual_lines = set(PurchaseOrderItem.objects.using("purchases")
                    .filter(order=po).values_list("product_id", "quantity"))
                if actual_lines != expected_lines:
                    raise CommandError(f"{number} already exists with different lines; refusing to alter it.")
            count("purchase_orders", made)

        sales_specs = [
            ("DEMO-SO-001", customers[0], [("DEMO-LAP-001", 1), ("DEMO-MOU-001", 2)], True),
            ("DEMO-SO-002", customers[1], [("DEMO-MON-001", 2), ("DEMO-KEY-001", 2)], True),
            ("DEMO-SO-003", customers[2], [("DEMO-ROU-001", 1), ("DEMO-SWI-001", 1)], False),
            ("DEMO-SO-004", customers[3], [("DEMO-PAP-001", 5), ("DEMO-USB-001", 1)], False),
        ]
        for number, customer, lines, confirm in sales_specs:
            so, made = SalesOrder.objects.using("sales").get_or_create(
                company_id=cid, order_number=number,
                defaults={"customer_id": customer.id, "status": SalesOrder.Status.DRAFT,
                          "notes": "DEMO DATA — safe test sales order"})
            if made:
                rows, subtotal = [], Decimal("0.00")
                for sku, qty in lines:
                    p = products[sku]
                    line = (p.selling_price * qty).quantize(Decimal("0.01"))
                    subtotal += line
                    rows.append(SalesOrderItem(order=so, product_id=p.id, quantity=Decimal(qty),
                                               unit_price=p.selling_price, subtotal=line))
                so.subtotal = so.total = subtotal
                so.save(using="sales", update_fields=["subtotal", "total", "updated_at"])
                SalesOrderItem.objects.using("sales").bulk_create(rows)
            if so.customer_id != customer.id:
                raise CommandError(f"{number} already exists for a different customer; refusing to reuse it.")
            expected_lines = {(products[sku].id, Decimal(qty)) for sku, qty in lines}
            if not made:
                actual_lines = set(SalesOrderItem.objects.using("sales")
                    .filter(order=so).values_list("product_id", "quantity"))
                if actual_lines != expected_lines:
                    raise CommandError(f"{number} already exists with different lines; refusing to confirm it.")
            count("sales_orders", made)

            if confirm and so.status == SalesOrder.Status.DRAFT:
                with transaction.atomic(using="sales"):
                    locked = SalesOrder.objects.using("sales").select_for_update().get(pk=so.pk, company_id=cid)
                    if locked.status == SalesOrder.Status.DRAFT:
                        locked.status = SalesOrder.Status.CONFIRMATION_PENDING
                        locked.save(using="sales", update_fields=["status", "updated_at"])
                if locked.status == SalesOrder.Status.CONFIRMATION_PENDING:
                    stock_out_many(
                        company_id=cid, warehouse_id=default_wh.id,
                        items=[{"product_id": row.product_id, "quantity": row.quantity}
                               for row in so.items.using("sales").all()],
                        idempotency_key=f"sales-order-{so.pk}-confirm-v1",
                        created_by=None, reference=f"SO-{so.pk}-CONFIRM",
                        notes=f"Demo stock deduction for {so.order_number}",
                    )
                    locked.status = SalesOrder.Status.CONFIRMED
                    locked.save(using="sales", update_fields=["status", "updated_at"])
                    count("confirmed_orders", True)

        self.stdout.write(self.style.SUCCESS("Demo seeding completed."))
        for key, value in sorted(counts.items()):
            self.stdout.write(f"  {key}: {value} newly created")
        self.stdout.write("Confirmed: DEMO-SO-001 and DEMO-SO-002 (inventory deducted through stock service).")
        self.stdout.write("Draft: DEMO-SO-003 and DEMO-SO-004; DEMO-PO-001 and DEMO-PO-002.")
        self.stdout.write("Only missing DEMO-prefixed records were created; no existing records were overwritten or deleted.")
