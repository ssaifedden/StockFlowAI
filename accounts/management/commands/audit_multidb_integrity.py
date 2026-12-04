from django.core.management.base import BaseCommand, CommandError
from accounts.models import Company
from auditlog.models import AuditEvent
from catalog.models import Category, Product
from crm.models import Customer, Supplier
from inventory.models import (
    StockBalance,
    StockCount,
    StockCountItem,
    StockMovement,
    StockOperation,
    StockTransfer,
    StockTransferItem,
    Warehouse,
)
from purchases.models import (
    GoodsReceipt,
    GoodsReceiptItem,
    PurchaseOrder,
    PurchaseOrderItem,
    SupplierReturn,
    SupplierReturnItem,
)
from sales.models import (
    InvoicePayment,
    InvoiceSequence,
    SalesInvoice,
    SalesInvoiceItem,
    SalesOrder,
    SalesOrderItem,
)


class Command(BaseCommand):
    help = (
        "Read-only integrity audit for cross-database IDs and tenant ownership. "
        "Exits with an error when missing or cross-company references are found."
    )

    # (model, database alias, field containing the referenced ID,
    #  target model, target alias, path to source company ID or None)
    REFERENCES = (
        # Inventory-internal references and warehouse tenant boundaries.
        (StockMovement, "inventory", "operation_id", StockOperation, "inventory", "company_id"),
        (StockTransfer, "inventory", "source_warehouse_id", Warehouse, "inventory", "company_id"),
        (StockTransfer, "inventory", "destination_warehouse_id", Warehouse, "inventory", "company_id"),
        (StockCount, "inventory", "warehouse_id", Warehouse, "inventory", "company_id"),
        # Receipt and return line IDs are scalar cross-model references.
        (GoodsReceiptItem, "purchases", "purchase_order_item_id", PurchaseOrderItem, "purchases", "receipt__company_id"),
        (SupplierReturnItem, "purchases", "goods_receipt_item_id", GoodsReceiptItem, "purchases", "supplier_return__company_id"),
        (Product, "catalog", "category_id", Category, "catalog", "company_id"),
        (StockBalance, "inventory", "product_id", Product, "catalog", "company_id"),
        (StockMovement, "inventory", "product_id", Product, "catalog", "company_id"),
        (StockTransferItem, "inventory", "product_id", Product, "catalog", "transfer__company_id"),
        (StockCountItem, "inventory", "product_id", Product, "catalog", "stock_count__company_id"),
        (SalesOrderItem, "sales", "product_id", Product, "catalog", "order__company_id"),
        (SalesInvoiceItem, "sales", "product_id", Product, "catalog", "invoice__company_id"),
        (PurchaseOrderItem, "purchases", "product_id", Product, "catalog", "order__company_id"),
        (GoodsReceiptItem, "purchases", "product_id", Product, "catalog", "receipt__company_id"),
        (SupplierReturnItem, "purchases", "product_id", Product, "catalog", "supplier_return__company_id"),
        (SalesOrder, "sales", "customer_id", Customer, "crm", "company_id"),
        (SalesInvoice, "sales", "customer_id", Customer, "crm", "company_id"),
        (PurchaseOrder, "purchases", "supplier_id", Supplier, "crm", "company_id"),
        (StockBalance, "inventory", "warehouse_id", Warehouse, "inventory", "company_id"),
        (StockMovement, "inventory", "warehouse_id", Warehouse, "inventory", "company_id"),
        (GoodsReceipt, "purchases", "warehouse_id", Warehouse, "inventory", "company_id"),
        (SupplierReturn, "purchases", "warehouse_id", Warehouse, "inventory", "company_id"),
        (SalesInvoice, "sales", "order_id", SalesOrder, "sales", "company_id"),
        (InvoicePayment, "sales", "invoice_id", SalesInvoice, "sales", "company_id"),
        (GoodsReceipt, "purchases", "order_id", PurchaseOrder, "purchases", "company_id"),
        (SupplierReturn, "purchases", "order_id", PurchaseOrder, "purchases", "company_id"),
    )

    TARGET_COMPANY_PATHS = {
        PurchaseOrderItem: "order__company_id",
        GoodsReceiptItem: "receipt__company_id",
    }

    COMPANY_SCOPED_MODELS = (
        (AuditEvent, "default"),
        (Category, "catalog"),
        (Product, "catalog"),
        (Warehouse, "inventory"),
        (StockBalance, "inventory"),
        (StockOperation, "inventory"),
        (StockMovement, "inventory"),
        (StockTransfer, "inventory"),
        (StockCount, "inventory"),
        (Customer, "crm"),
        (Supplier, "crm"),
        (SalesOrder, "sales"),
        (SalesInvoice, "sales"),
        (InvoiceSequence, "sales"),
        (InvoicePayment, "sales"),
        (PurchaseOrder, "purchases"),
        (GoodsReceipt, "purchases"),
        (SupplierReturn, "purchases"),
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--show-limit",
            type=int,
            default=50,
            help="Maximum number of failing rows shown per check (default: 50).",
        )

    def handle(self, *args, **options):
        show_limit = options["show_limit"]
        if show_limit < 1:
            raise CommandError("--show-limit must be at least 1.")

        self.stdout.write(self.style.MIGRATE_HEADING("StockFlowAI multi-database integrity audit"))
        self.stdout.write("Mode: READ ONLY (no inserts, updates, or deletes)")

        company_ids = set(
            Company.objects.using("default").values_list("id", flat=True)
        )
        failures = 0
        checks = 0

        # Every company-scoped record must reference a company in default.
        for model, alias in self.COMPANY_SCOPED_MODELS:
            checks += 1
            invalid = []
            total = 0
            for row_id, company_id in model.objects.using(alias).values_list(
                "id", "company_id"
            ).iterator(chunk_size=2000):
                total += 1
                if company_id not in company_ids:
                    invalid.append((row_id, company_id))
            if invalid:
                failures += len(invalid)
                self._report(
                    f"{alias}.{model.__name__}.company_id",
                    total,
                    invalid,
                    show_limit,
                )
            else:
                self.stdout.write(self.style.SUCCESS(
                    f"PASS {alias}.{model.__name__}.company_id ({total} rows)"
                ))

        # Cross-database references must exist and, where applicable,
        # belong to the same company as the source record.
        for source, source_alias, field, target, target_alias, company_path in self.REFERENCES:
            checks += 1
            target_company_path = self.TARGET_COMPANY_PATHS.get(
                target, "company_id"
            )
            target_rows = target.objects.using(target_alias).values_list(
                "id", target_company_path
            )
            target_map = dict(target_rows.iterator(chunk_size=2000))
            source_values = [field, "id"]
            if company_path:
                source_values.append(company_path)
            invalid = []
            total = 0
            for row in source.objects.using(source_alias).values_list(*source_values).iterator(
                chunk_size=2000
            ):
                total += 1
                source_id, target_id = row[1], row[0]
                source_company_id = row[2] if company_path else None
                # Nullable scalar/FK references represent an intentional absence.
                if target_id is None:
                    continue
                target_company_id = target_map.get(target_id, "__MISSING__")
                reason = None
                if target_company_id == "__MISSING__":
                    reason = f"missing {target.__name__} id={target_id}"
                elif (
                    source_company_id is not None
                    and target_company_id != source_company_id
                ):
                    reason = (
                        f"company mismatch: source={source_company_id}, "
                        f"target={target_company_id}"
                    )
                if reason:
                    invalid.append((source_id, target_id, reason))
            if invalid:
                failures += len(invalid)
                self._report(
                    f"{source_alias}.{source.__name__}.{field} -> "
                    f"{target_alias}.{target.__name__}",
                    total,
                    invalid,
                    show_limit,
                )
            else:
                self.stdout.write(self.style.SUCCESS(
                    f"PASS {source_alias}.{source.__name__}.{field} "
                    f"-> {target_alias}.{target.__name__} ({total} rows)"
                ))

        self.stdout.write("")
        if failures:
            self.stdout.write(self.style.ERROR(
                f"FAIL: {failures} integrity issue(s) across {checks} checks. "
                "No data was changed."
            ))
            raise CommandError("Integrity audit failed.")
        self.stdout.write(self.style.SUCCESS(
            f"PASS: {checks} checks completed with no integrity issues."
        ))

    def _report(self, label, total, invalid, show_limit):
        self.stdout.write(self.style.ERROR(
            f"FAIL {label}: {len(invalid)} invalid row(s) among {total}"
        ))
        for item in invalid[:show_limit]:
            self.stdout.write(f"  - {item}")
        if len(invalid) > show_limit:
            self.stdout.write(
                f"  ... {len(invalid) - show_limit} additional row(s) omitted"
            )
