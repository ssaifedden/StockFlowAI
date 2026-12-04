
from django.db import IntegrityError, transaction
from django.core.exceptions import ValidationError

from .models import Warehouse, StockBalance, StockMovement
from eventing.models import enqueue_event
from decimal import Decimal, InvalidOperation




def validate_product_belongs_to_company(*, company_id, product_id, require_active=True):
    """Validate a scalar product reference through Catalog's protected service contract."""
    import json, urllib.error, urllib.request
    from django.conf import settings
    secret=settings.CATALOG_INTERNAL_SHARED_SECRET
    if not secret: raise ValidationError("Catalog validation is not configured.")
    req=urllib.request.Request(
        f"{settings.CATALOG_SERVICE_URL}/api/catalog/internal/validate-product/{product_id}/",
        data=json.dumps({"company_id":company_id,"require_active":require_active}).encode(),
        headers={"X-Service-Token":secret,"Content-Type":"application/json"},method="POST")
    try:
        with urllib.request.urlopen(req,timeout=4) as response: result=json.loads(response.read().decode())
    except urllib.error.HTTPError as exc:
        if exc.code in (404,409): raise ValidationError("Product not found, inactive, or outside this company.") from exc
        raise ValidationError("Catalog rejected product validation.") from exc
    except (urllib.error.URLError,TimeoutError,ValueError) as exc:
        raise ValidationError("Catalog service unavailable; operation was not applied.") from exc
    if not result.get("valid"): raise ValidationError("Product not found, inactive, or outside this company.")



def validate_stock_quantity(value, *, allow_zero=False):
    try:
        quantity = Decimal(str(value))
    except (TypeError, ValueError, InvalidOperation):
        raise ValidationError("Invalid quantity.")

    if not quantity.is_finite():
        raise ValidationError("Invalid quantity.")

    if allow_zero:
        if quantity < 0:
            raise ValidationError("Quantity cannot be negative.")
    else:
        if quantity <= 0:
            raise ValidationError("Quantity must be greater than zero.")

    try:
        normalized = quantity.quantize(Decimal("0.001"))
    except InvalidOperation:
        raise ValidationError("Invalid quantity.")

    if normalized != quantity:
        raise ValidationError(
            "Quantity cannot have more than 3 decimal places."
        )

    if normalized > Decimal("99999999999.999"):
        raise ValidationError("Quantity is too large.")

    return normalized




def stock_in(
    *,
    company_id,
    warehouse_id,
    product_id,
    quantity,
    created_by=None,
    reference="",
    notes=""
):
    quantity = validate_stock_quantity(quantity)

    validate_product_belongs_to_company(
        company_id=company_id,
        product_id=product_id
    )

    with transaction.atomic():

        # Lock the warehouse to serialize stock operations.
        try:
            warehouse = (
                Warehouse.objects
                .select_for_update()
                .get(
                    id=warehouse_id,
                    company_id=company_id,
                    is_active=True
                )
            )
        except Warehouse.DoesNotExist:
            raise ValidationError("Warehouse not found or inactive.")

        # Get or create the stock balance.
        balance, created = (
            StockBalance.objects
            .get_or_create(
                company_id=company_id,
                warehouse=warehouse,
                product_id=product_id,
                defaults={
                    'quantity': Decimal('0.000'),
                    'minimum_stock': Decimal('0.000')
                }
            )
        )

        # Lock the balance before updating it.
        balance = (
            StockBalance.objects
            .select_for_update()
            .get(id=balance.id)
        )

        quantity_before = balance.quantity
        quantity_after = quantity_before + quantity

        # Update stock balance.
        balance.quantity = quantity_after
        balance.save(
            update_fields=['quantity', 'updated_at']
        )

        # Create stock movement history.
        movement = StockMovement.objects.create(
            company_id=company_id,
            warehouse=warehouse,
            product_id=product_id,
            movement_type=StockMovement.MovementType.IN,
            quantity=quantity,
            quantity_before=quantity_before,
            quantity_after=quantity_after,
            created_by=created_by,
            reference=reference,
            notes=notes
        )
        enqueue_event(
            aggregate_type="StockMovement",
            aggregate_id=movement.pk,
            event_type="inventory.stock_in.completed",
            payload={
                "company_id": company_id,
                "warehouse_id": warehouse.id,
                "movement_id": movement.pk,
                "product_id": product_id,
                "quantity": format(quantity, ".3f"),
                "reference": reference,
            },
        )

        return movement

def stock_out(
    *,
    company_id,
    warehouse_id,
    product_id,
    quantity,
    created_by=None,
    reference="",
    notes=""
):
    quantity = validate_stock_quantity(quantity)

    validate_product_belongs_to_company(
        company_id=company_id,
        product_id=product_id
    )

    with transaction.atomic():

        # Lock the warehouse to serialize stock operations.
        try:
            warehouse = (
                Warehouse.objects
                .select_for_update()
                .get(
                    id=warehouse_id,
                    company_id=company_id,
                    is_active=True
                )
            )
        except Warehouse.DoesNotExist:
            raise ValidationError("Warehouse not found or inactive.")

        # Find the existing stock balance.
        try:
            balance = (
                StockBalance.objects
                .select_for_update()
                .get(
                    company_id=company_id,
                    warehouse=warehouse,
                    product_id=product_id
                )
            )
        except StockBalance.DoesNotExist:
            raise ValidationError("No stock balance found for this product.")

        quantity_before = balance.quantity

        # Prevent negative stock.
        if quantity > quantity_before:
            raise ValidationError(
                f"Insufficient stock. Available quantity: {quantity_before}"
            )

        quantity_after = quantity_before - quantity

        # Update stock balance.
        balance.quantity = quantity_after
        balance.save(
            update_fields=['quantity', 'updated_at']
        )

        # Create stock movement history.
        movement = StockMovement.objects.create(
            company_id=company_id,
            warehouse=warehouse,
            product_id=product_id,
            movement_type=StockMovement.MovementType.OUT,
            quantity=quantity,
            quantity_before=quantity_before,
            quantity_after=quantity_after,
            created_by=created_by,
            reference=reference,
            notes=notes
        )
        enqueue_event(
            aggregate_type="StockMovement",
            aggregate_id=movement.pk,
            event_type="inventory.stock_out.completed",
            payload={
                "company_id": company_id,
                "warehouse_id": warehouse.id,
                "movement_id": movement.pk,
                "product_id": product_id,
                "quantity": format(quantity, ".3f"),
                "reference": reference,
            },
        )

        return movement

def stock_adjustment(
    *,
    company_id,
    warehouse_id,
    product_id,
    new_quantity,
    created_by=None,
    reference="",
    notes=""
):
    new_quantity = validate_stock_quantity(
        new_quantity,
        allow_zero=True
    )

    validate_product_belongs_to_company(
        company_id=company_id,
        product_id=product_id
    )

    with transaction.atomic():

        try:
            warehouse = (
                Warehouse.objects
                .select_for_update()
                .get(
                    id=warehouse_id,
                    company_id=company_id,
                    is_active=True
                )
            )
        except Warehouse.DoesNotExist:
            raise ValidationError("Warehouse not found or inactive.")

        try:
            balance = (
                StockBalance.objects
                .select_for_update()
                .get(
                    company_id=company_id,
                    warehouse=warehouse,
                    product_id=product_id
                )
            )
        except StockBalance.DoesNotExist:
            raise ValidationError("No stock balance found for this product.")

        quantity_before = balance.quantity
        difference = new_quantity - quantity_before

        if difference == 0:
            raise ValidationError(
                "No adjustment needed. Quantity is unchanged."
            )

        balance.quantity = new_quantity
        balance.save(
            update_fields=['quantity', 'updated_at']
        )

        movement = StockMovement.objects.create(
            company_id=company_id,
            warehouse=warehouse,
            product_id=product_id,
            movement_type=StockMovement.MovementType.ADJUSTMENT,
            quantity=abs(difference),
            quantity_before=quantity_before,
            quantity_after=new_quantity,
            created_by=created_by,
            reference=reference,
            notes=notes
        )
        enqueue_event(
            aggregate_type="StockMovement",
            aggregate_id=movement.pk,
            event_type="inventory.stock_adjustment.completed",
            payload={
                "company_id": company_id,
                "warehouse_id": warehouse.id,
                "movement_id": movement.pk,
                "product_id": product_id,
                "quantity": format(abs(difference), ".3f"),
                "delta": format(difference, ".3f"),
                "quantity_before": format(quantity_before, ".3f"),
                "quantity_after": format(new_quantity, ".3f"),
                "reference": reference,
            },
        )

        return movement


def stock_out_many(
    *,
    company_id,
    warehouse_id,
    items,
    idempotency_key,
    created_by=None,
    reference="",
    notes=""
):
    """
    Deduct multiple products from one warehouse atomically.

    Returns:
        operation, movements, created

    created:
        True  -> New operation executed.
        False -> Existing operation returned (idempotent retry).
    """

    import hashlib
    import json

    from .models import StockOperation

    # ==========================================
    # 1. Validate idempotency key
    # ==========================================

    if not isinstance(idempotency_key, str):
        raise ValidationError("Invalid idempotency key.")

    idempotency_key = idempotency_key.strip()

    if not idempotency_key or len(idempotency_key) > 100:
        raise ValidationError("Invalid idempotency key.")

    # ==========================================
    # 2. Validate items
    # ==========================================

    if not isinstance(items, list) or not items:
        raise ValidationError("At least one item is required.")

    normalized_items = []
    seen_products = set()

    for item in items:

        if not isinstance(item, dict):
            raise ValidationError("Each item must be an object.")

        # Validate product ID
        raw_product_id = item.get("product_id")

        if isinstance(raw_product_id, bool):
            raise ValidationError("Invalid product ID.")

        if isinstance(raw_product_id, int):
            product_id = raw_product_id

        elif (
            isinstance(raw_product_id, str)
            and raw_product_id.isdecimal()
        ):
            product_id = int(raw_product_id)

        else:
            raise ValidationError("Invalid product ID.")

        if product_id <= 0:
            raise ValidationError("Invalid product ID.")

        # Validate quantity
        try:
            quantity = Decimal(str(item.get("quantity")))
        except (TypeError, ValueError, ArithmeticError):
            raise ValidationError("Invalid quantity.")

        if not quantity.is_finite() or quantity <= 0:
            raise ValidationError(
                "Every quantity must be greater than zero."
            )

        # Allow trailing zeros but reject real precision > 3
        try:
            normalized_quantity = quantity.quantize(
                Decimal("0.001")
            )
        except InvalidOperation:
            raise ValidationError("Invalid quantity.")

        if normalized_quantity != quantity:
            raise ValidationError(
                "Quantity cannot have more than 3 decimal places."
            )

        # Match DecimalField(max_digits=14, decimal_places=3)
        if normalized_quantity > Decimal("99999999999.999"):
            raise ValidationError("Quantity is too large.")

        quantity = normalized_quantity

        # Reject duplicate products
        if product_id in seen_products:
            raise ValidationError(
                f"Duplicate product ID: {product_id}"
            )

        seen_products.add(product_id)

        normalized_items.append({
            "product_id": product_id,
            "quantity": quantity
        })

    # ==========================================
    # 3. Sort products
    # ==========================================

    normalized_items.sort(
        key=lambda item: item["product_id"]
    )

    # ==========================================
    # 4. Generate deterministic request hash
    # ==========================================

    hash_payload = {
        "company_id": company_id,
        "warehouse_id": warehouse_id,
        "operation_type": "STOCK_OUT",
        "reference": reference,
        "notes": notes, 
        "items": [
            {
                "product_id": item["product_id"],
                "quantity": format(item["quantity"], ".3f")
            }
            for item in normalized_items
        ]
    }

    serialized_payload = json.dumps(
        hash_payload,
        sort_keys=True,
        separators=(",", ":")
    )

    request_hash = hashlib.sha256(
        serialized_payload.encode("utf-8")
    ).hexdigest()

    # ==========================================
    # 5. Start atomic transaction
    # ==========================================

    with transaction.atomic():

        # ======================================
        # 6. Create or retrieve operation
        # ======================================

        operation, created = (
            StockOperation.objects
            .get_or_create(
                company_id=company_id,
                idempotency_key=idempotency_key,
                defaults={
                    "operation_type": (
                        StockOperation.OperationType.STOCK_OUT
                    ),
                    "request_hash": request_hash
                }
            )
        )

        # Lock operation record
        operation = (
            StockOperation.objects
            .select_for_update()
            .get(id=operation.id)
        )

        # ======================================
        # 7. Handle repeated requests
        # ======================================

        if not created:

            if (
                operation.operation_type
                != StockOperation.OperationType.STOCK_OUT
                or operation.request_hash != request_hash
            ):
                raise ValidationError(
                    "Idempotency key already used with different data."
                )

            existing_movements = list(
                operation.movements
                .order_by("id")
            )

            return operation, existing_movements, False

        # A matching idempotent retry returns its original result even
        # if a referenced catalog product was deactivated after execution.
        # Validate catalog ownership only for a genuinely new operation.
        for item in normalized_items:
            validate_product_belongs_to_company(
                company_id=company_id,
                product_id=item["product_id"]
            )

        # ======================================
        # 8. Lock active warehouse
        # ======================================

        try:
            warehouse = (
                Warehouse.objects
                .select_for_update()
                .get(
                    id=warehouse_id,
                    company_id=company_id,
                    is_active=True
                )
            )

        except Warehouse.DoesNotExist:
            raise ValidationError(
                "Warehouse not found or inactive."
            )

        # ======================================
        # 9. Lock all stock balances
        # ======================================

        product_ids = [
            item["product_id"]
            for item in normalized_items
        ]

        balances = list(
            StockBalance.objects
            .select_for_update()
            .filter(
                company_id=company_id,
                warehouse=warehouse,
                product_id__in=product_ids
            )
            .order_by("product_id")
        )

        balances_by_product = {
            balance.product_id: balance
            for balance in balances
        }

        # ======================================
        # 10. Validate ALL products first
        # ======================================

        for item in normalized_items:

            product_id = item["product_id"]
            quantity = item["quantity"]

            balance = balances_by_product.get(product_id)

            if balance is None:
                raise ValidationError(
                    f"No stock balance found for product {product_id}."
                )

            if quantity > balance.quantity:
                raise ValidationError(
                    f"Insufficient stock for product {product_id}. "
                    f"Available: {balance.quantity}, "
                    f"Requested: {quantity}."
                )

        # ======================================
        # 11. Deduct stock and create movements
        # ======================================

        movements = []

        for item in normalized_items:

            product_id = item["product_id"]
            quantity = item["quantity"]

            balance = balances_by_product[product_id]

            quantity_before = balance.quantity
            quantity_after = quantity_before - quantity

            # Update balance
            balance.quantity = quantity_after

            balance.save(
                update_fields=[
                    "quantity",
                    "updated_at"
                ]
            )

            # Create movement history
            movement = StockMovement.objects.using(
                "inventory"
            ).create(
                company_id=company_id,
                operation=operation,
                warehouse=warehouse,
                product_id=product_id,
                movement_type=StockMovement.MovementType.OUT,
                quantity=quantity,
                quantity_before=quantity_before,
                quantity_after=quantity_after,
                created_by=created_by,
                reference=reference,
                notes=notes
            )

            movements.append(movement)

        # ======================================
        # 12. Return result
        # ======================================

        enqueue_event(aggregate_type="StockOperation",aggregate_id=operation.pk,event_type="inventory.stock_out.completed",payload={"company_id":company_id,"warehouse_id":warehouse_id,"operation_id":operation.pk,"idempotency_key":idempotency_key,"items":[{"product_id":row["product_id"],"quantity":format(row["quantity"],".3f")} for row in normalized_items]})
        return operation, movements, True


def stock_in_many(
    *,
    company_id,
    warehouse_id,
    items,
    idempotency_key,
    created_by=None,
    reference="",
    notes="",
    allow_inactive_products=False,
):
    """
    Add multiple products atomically with idempotent retry support.

    allow_inactive_products is reserved for trusted reversals of previously
    recorded stock deductions (for example, cancelling a confirmed sale).
    Company ownership is always validated.
    """
    import hashlib
    import json
    from .models import StockOperation

    if not isinstance(idempotency_key, str):
        raise ValidationError("Invalid idempotency key.")
    idempotency_key = idempotency_key.strip()
    if not idempotency_key or len(idempotency_key) > 100:
        raise ValidationError("Invalid idempotency key.")
    if not isinstance(items, list) or not items:
        raise ValidationError("At least one item is required.")

    normalized_items = []
    seen_products = set()
    for item in items:
        if not isinstance(item, dict):
            raise ValidationError("Each item must be an object.")
        raw_product_id = item.get("product_id")
        if isinstance(raw_product_id, bool):
            raise ValidationError("Invalid product ID.")
        if isinstance(raw_product_id, int):
            product_id = raw_product_id
        elif isinstance(raw_product_id, str) and raw_product_id.isdecimal():
            product_id = int(raw_product_id)
        else:
            raise ValidationError("Invalid product ID.")
        if product_id <= 0 or product_id in seen_products:
            raise ValidationError("Invalid or duplicate product ID.")
        quantity = validate_stock_quantity(item.get("quantity"))
        seen_products.add(product_id)
        normalized_items.append({"product_id": product_id, "quantity": quantity})

    normalized_items.sort(key=lambda item: item["product_id"])
    payload = {
        "company_id": company_id,
        "warehouse_id": warehouse_id,
        "operation_type": "STOCK_IN",
        "reference": reference,
        "notes": notes,
        "items": [
            {"product_id": item["product_id"], "quantity": format(item["quantity"], ".3f")}
            for item in normalized_items
        ],
    }
    request_hash = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()

    with transaction.atomic():
        operation, created = StockOperation.objects.get_or_create(
            company_id=company_id,
            idempotency_key=idempotency_key,
            defaults={
                "operation_type": StockOperation.OperationType.STOCK_IN,
                "request_hash": request_hash,
            },
        )
        operation = StockOperation.objects.select_for_update().get(pk=operation.pk)
        if not created:
            if (
                operation.operation_type != StockOperation.OperationType.STOCK_IN
                or operation.request_hash != request_hash
            ):
                raise ValidationError("Idempotency key already used with different data.")
            return operation, list(operation.movements.order_by("id")), False

        for item in normalized_items:
            validate_product_belongs_to_company(
                company_id=company_id,
                product_id=item["product_id"],
                require_active=not allow_inactive_products,
            )

        try:
            warehouse = Warehouse.objects.select_for_update().get(
                id=warehouse_id, company_id=company_id, is_active=True
            )
        except Warehouse.DoesNotExist:
            raise ValidationError("Warehouse not found or inactive.")

        movements = []
        for item in normalized_items:
            balance, _ = StockBalance.objects.get_or_create(
                company_id=company_id,
                warehouse=warehouse,
                product_id=item["product_id"],
                defaults={"quantity": Decimal("0.000"), "minimum_stock": Decimal("0.000")},
            )
            balance = StockBalance.objects.select_for_update().get(pk=balance.pk)
            before = balance.quantity
            after = before + item["quantity"]
            balance.quantity = after
            balance.save(update_fields=["quantity", "updated_at"])
            movement = StockMovement.objects.create(
                company_id=company_id,
                operation=operation,
                warehouse=warehouse,
                product_id=item["product_id"],
                movement_type=StockMovement.MovementType.IN,
                quantity=item["quantity"],
                quantity_before=before,
                quantity_after=after,
                created_by=created_by,
                reference=reference,
                notes=notes,
            )
            movements.append(movement)

        enqueue_event(aggregate_type="StockOperation",aggregate_id=operation.pk,event_type="inventory.stock_in.completed",payload={"company_id":company_id,"warehouse_id":warehouse_id,"operation_id":operation.pk,"idempotency_key":idempotency_key,"items":[{"product_id":row["product_id"],"quantity":format(row["quantity"],".3f")} for row in normalized_items]})
        return operation, movements, True



def transfer_stock(
    *,
    company_id,
    source_warehouse_id,
    destination_warehouse_id,
    items,
    idempotency_key,
    created_by=None,
    reference="",
    notes="",
):
    """Move multiple products between warehouses in one inventory transaction."""
    import hashlib
    import json
    from .models import StockTransfer, StockTransferItem

    if source_warehouse_id == destination_warehouse_id:
        raise ValidationError("Source and destination warehouses must be different.")
    if not isinstance(idempotency_key, str):
        raise ValidationError("Invalid idempotency key.")
    idempotency_key = idempotency_key.strip()
    if not idempotency_key or len(idempotency_key) > 100:
        raise ValidationError("Invalid idempotency key.")
    if not isinstance(items, list) or not items:
        raise ValidationError("At least one transfer item is required.")

    normalized = []
    seen = set()
    for item in items:
        if not isinstance(item, dict):
            raise ValidationError("Each item must be an object.")
        product_id = item.get("product_id")
        if isinstance(product_id, bool) or not isinstance(product_id, int) or product_id <= 0:
            raise ValidationError("Invalid product ID.")
        if product_id in seen:
            raise ValidationError(f"Duplicate product ID: {product_id}.")
        seen.add(product_id)
        quantity = validate_stock_quantity(item.get("quantity"))
        normalized.append({"product_id": product_id, "quantity": quantity})
    normalized.sort(key=lambda row: row["product_id"])

    payload = {
        "company_id": company_id,
        "source_warehouse_id": source_warehouse_id,
        "destination_warehouse_id": destination_warehouse_id,
        "reference": reference,
        "notes": notes,
        "items": [
            {"product_id": row["product_id"], "quantity": format(row["quantity"], ".3f")}
            for row in normalized
        ],
    }
    request_hash = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()

    with transaction.atomic():
        existing = StockTransfer.objects.filter(
            company_id=company_id, idempotency_key=idempotency_key
        ).first()
        if existing:
            if existing.request_hash != request_hash:
                raise ValidationError("Idempotency key already used with different data.")
            return existing, False

        for row in normalized:
            validate_product_belongs_to_company(
                company_id=company_id, product_id=row["product_id"]
            )

        warehouse_ids = sorted([source_warehouse_id, destination_warehouse_id])
        warehouses = list(
            Warehouse.objects.select_for_update().filter(
                id__in=warehouse_ids, company_id=company_id, is_active=True
            ).order_by("id")
        )
        if len(warehouses) != 2:
            raise ValidationError("Source or destination warehouse not found or inactive.")
        warehouse_by_id = {warehouse.id: warehouse for warehouse in warehouses}
        source = warehouse_by_id[source_warehouse_id]
        destination = warehouse_by_id[destination_warehouse_id]

        product_ids = [row["product_id"] for row in normalized]
        for product_id in product_ids:
            StockBalance.objects.get_or_create(
                company_id=company_id,
                warehouse=destination,
                product_id=product_id,
                defaults={"quantity": Decimal("0.000"), "minimum_stock": Decimal("0.000")},
            )

        balances = list(
            StockBalance.objects.select_for_update().filter(
                company_id=company_id,
                warehouse_id__in=warehouse_ids,
                product_id__in=product_ids,
            ).order_by("warehouse_id", "product_id")
        )
        balance_map = {(b.warehouse_id, b.product_id): b for b in balances}

        for row in normalized:
            source_balance = balance_map.get((source.id, row["product_id"]))
            if source_balance is None or source_balance.quantity < row["quantity"]:
                available = source_balance.quantity if source_balance else Decimal("0.000")
                raise ValidationError(
                    f"Insufficient stock for product {row['product_id']}. Available: {available}."
                )

        try:
            # A concurrent request may have passed the initial lookup while
            # waiting for the same warehouse locks. Use a savepoint so a
            # unique-key collision does not poison the outer transaction.
            with transaction.atomic():
                transfer = StockTransfer.objects.create(
                    company_id=company_id,
                    source_warehouse=source,
                    destination_warehouse=destination,
                    idempotency_key=idempotency_key,
                    request_hash=request_hash,
                    reference=reference,
                    notes=notes,
                    created_by=created_by,
                )
        except IntegrityError:
            existing = StockTransfer.objects.filter(
                company_id=company_id, idempotency_key=idempotency_key
            ).first()
            if existing is None:
                raise
            if existing.request_hash != request_hash:
                raise ValidationError("Idempotency key already used with different data.")
            return existing, False
        for row in normalized:
            product_id, quantity = row["product_id"], row["quantity"]
            source_balance = balance_map[(source.id, product_id)]
            destination_balance = balance_map[(destination.id, product_id)]

            source_before = source_balance.quantity
            destination_before = destination_balance.quantity
            source_balance.quantity -= quantity
            destination_balance.quantity += quantity
            source_balance.save(update_fields=["quantity", "updated_at"])
            destination_balance.save(update_fields=["quantity", "updated_at"])

            StockTransferItem.objects.create(
                transfer=transfer, product_id=product_id, quantity=quantity
            )
            StockMovement.objects.create(
                company_id=company_id, warehouse=source, product_id=product_id,
                movement_type=StockMovement.MovementType.OUT, quantity=quantity,
                quantity_before=source_before, quantity_after=source_balance.quantity,
                created_by=created_by, reference=f"TRANSFER-{transfer.id}-OUT",
                notes=notes or f"Transfer to warehouse {destination.id}",
            )
            StockMovement.objects.create(
                company_id=company_id, warehouse=destination, product_id=product_id,
                movement_type=StockMovement.MovementType.IN, quantity=quantity,
                quantity_before=destination_before, quantity_after=destination_balance.quantity,
                created_by=created_by, reference=f"TRANSFER-{transfer.id}-IN",
                notes=notes or f"Transfer from warehouse {source.id}",
            )
        enqueue_event(
            aggregate_type="StockTransfer",
            aggregate_id=transfer.pk,
            event_type="inventory.stock_transfer.completed",
            payload={
                "company_id": company_id,
                "transfer_id": transfer.pk,
                "source_warehouse_id": source.pk,
                "destination_warehouse_id": destination.pk,
                "items": [
                    {"product_id": row["product_id"], "quantity": format(row["quantity"], ".3f")}
                    for row in normalized
                ],
            },
        )
        return transfer, True


def complete_stock_count(
    *, company_id, warehouse_id, items, idempotency_key,
    created_by=None, reference="", notes=""
):
    """Apply a physical count atomically and retain an immutable variance record."""
    import hashlib
    import json
    from django.utils import timezone
    from .models import StockCount, StockCountItem

    if not isinstance(idempotency_key, str) or not idempotency_key.strip() or len(idempotency_key.strip()) > 100:
        raise ValidationError("A valid idempotency key is required.")
    if not isinstance(items, list) or not items:
        raise ValidationError("At least one counted item is required.")

    normalized, seen = [], set()
    for row in items:
        if not isinstance(row, dict):
            raise ValidationError("Each count item must be an object.")
        product_id = row.get("product_id")
        if isinstance(product_id, bool) or not isinstance(product_id, int) or product_id <= 0 or product_id in seen:
            raise ValidationError("Invalid or duplicate product ID.")
        counted = validate_stock_quantity(row.get("counted_quantity"), allow_zero=True)
        seen.add(product_id)
        normalized.append({"product_id": product_id, "counted_quantity": counted})
    normalized.sort(key=lambda row: row["product_id"])
    payload = {
        "company_id": company_id, "warehouse_id": warehouse_id,
        "reference": reference, "notes": notes,
        "items": [{"product_id": r["product_id"], "counted_quantity": format(r["counted_quantity"], ".3f")} for r in normalized],
    }
    request_hash = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()

    with transaction.atomic():
        existing = StockCount.objects.filter(
            company_id=company_id, idempotency_key=idempotency_key.strip()
        ).first()
        if existing:
            if existing.request_hash != request_hash:
                raise ValidationError("Idempotency key already used with different count data.")
            return existing, False

        try:
            warehouse = Warehouse.objects.select_for_update().get(
                id=warehouse_id, company_id=company_id, is_active=True
            )
        except Warehouse.DoesNotExist:
            raise ValidationError("Warehouse not found or inactive.")

        for row in normalized:
            validate_product_belongs_to_company(company_id=company_id, product_id=row["product_id"])

        balances = {}
        for row in normalized:
            balance, _ = StockBalance.objects.get_or_create(
                company_id=company_id, warehouse=warehouse, product_id=row["product_id"],
                defaults={"quantity": Decimal("0.000"), "minimum_stock": Decimal("0.000")},
            )
            balances[row["product_id"]] = balance.id
        locked = {
            b.product_id: b for b in StockBalance.objects.select_for_update()
            .filter(id__in=list(balances.values())).order_by("product_id")
        }
        try:
            # Warehouse locking serializes counts for this location, while
            # the savepoint handles the same key racing across different
            # request paths without leaving the outer transaction broken.
            with transaction.atomic():
                count = StockCount.objects.create(
                    company_id=company_id, warehouse=warehouse, idempotency_key=idempotency_key.strip(),
                    request_hash=request_hash, reference=reference, notes=notes, created_by=created_by,
                    completed_at=timezone.now(),
                )
        except IntegrityError:
            existing = StockCount.objects.filter(
                company_id=company_id, idempotency_key=idempotency_key.strip()
            ).first()
            if existing is None:
                raise
            if existing.request_hash != request_hash:
                raise ValidationError("Idempotency key already used with different count data.")
            return existing, False
        for row in normalized:
            balance = locked[row["product_id"]]
            before = balance.quantity
            counted = row["counted_quantity"]
            variance = counted - before
            StockCountItem.objects.create(
                stock_count=count, product_id=row["product_id"],
                system_quantity=before, counted_quantity=counted, variance=variance,
            )
            if variance:
                balance.quantity = counted
                balance.save(update_fields=["quantity", "updated_at"])
                StockMovement.objects.create(
                    company_id=company_id, warehouse=warehouse, product_id=row["product_id"],
                    movement_type=StockMovement.MovementType.ADJUSTMENT,
                    quantity=abs(variance), quantity_before=before, quantity_after=counted,
                    created_by=created_by, reference=reference or f"STOCK-COUNT-{count.id}",
                    notes=notes or f"Physical stock count variance: {variance}",
                )
        enqueue_event(
            aggregate_type="StockCount",
            aggregate_id=count.pk,
            event_type="inventory.stock_count.completed",
            payload={
                "company_id": company_id,
                "stock_count_id": count.pk,
                "warehouse_id": warehouse.pk,
                "items": [
                    {
                        "product_id": row["product_id"],
                        "system_quantity": format(
                            locked[row["product_id"]].quantity - (
                                row["counted_quantity"] - locked[row["product_id"]].quantity
                            ), ".3f"
                        ),
                        "counted_quantity": format(row["counted_quantity"], ".3f"),
                    }
                    for row in normalized
                ],
            },
        )
        return count, True
