
from django.db import transaction
from django.core.exceptions import ValidationError

from .models import Warehouse, StockBalance, StockMovement
from decimal import Decimal, InvalidOperation




def validate_product_belongs_to_company(*, company_id, product_id, require_active=True):
    """
    Validate a product reference against the catalog database.

    Product IDs are scalar references across databases, so the inventory
    database cannot enforce this relationship with a foreign key.
    """
    from catalog.models import Product

    product_query = Product.objects.using("catalog").filter(
        id=product_id,
        company_id=company_id,
    )
    if require_active:
        product_query = product_query.filter(is_active=True)

    if not product_query.exists():
        message = (
            "Product not found, inactive, or does not belong to this company."
            if require_active
            else "Product not found or does not belong to this company."
        )
        raise ValidationError(message)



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

    with transaction.atomic(using='inventory'):

        # Lock the warehouse to serialize stock operations.
        try:
            warehouse = (
                Warehouse.objects.using('inventory')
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
            StockBalance.objects.using('inventory')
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
            StockBalance.objects.using('inventory')
            .select_for_update()
            .get(id=balance.id)
        )

        quantity_before = balance.quantity
        quantity_after = quantity_before + quantity

        # Update stock balance.
        balance.quantity = quantity_after
        balance.save(
            using='inventory',
            update_fields=['quantity', 'updated_at']
        )

        # Create stock movement history.
        movement = StockMovement.objects.using('inventory').create(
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

    with transaction.atomic(using='inventory'):

        # Lock the warehouse to serialize stock operations.
        try:
            warehouse = (
                Warehouse.objects.using('inventory')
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
                StockBalance.objects.using('inventory')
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
            using='inventory',
            update_fields=['quantity', 'updated_at']
        )

        # Create stock movement history.
        movement = StockMovement.objects.using('inventory').create(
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

    with transaction.atomic(using='inventory'):

        try:
            warehouse = (
                Warehouse.objects.using('inventory')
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
                StockBalance.objects.using('inventory')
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
            using='inventory',
            update_fields=['quantity', 'updated_at']
        )

        movement = StockMovement.objects.using('inventory').create(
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

    with transaction.atomic(using="inventory"):

        # ======================================
        # 6. Create or retrieve operation
        # ======================================

        operation, created = (
            StockOperation.objects.using("inventory")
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
            StockOperation.objects.using("inventory")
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
                operation.movements.using("inventory")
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
                Warehouse.objects.using("inventory")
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
            StockBalance.objects.using("inventory")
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
                using="inventory",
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

    with transaction.atomic(using="inventory"):
        operation, created = StockOperation.objects.using("inventory").get_or_create(
            company_id=company_id,
            idempotency_key=idempotency_key,
            defaults={
                "operation_type": StockOperation.OperationType.STOCK_IN,
                "request_hash": request_hash,
            },
        )
        operation = StockOperation.objects.using("inventory").select_for_update().get(pk=operation.pk)
        if not created:
            if (
                operation.operation_type != StockOperation.OperationType.STOCK_IN
                or operation.request_hash != request_hash
            ):
                raise ValidationError("Idempotency key already used with different data.")
            return operation, list(operation.movements.using("inventory").order_by("id")), False

        for item in normalized_items:
            validate_product_belongs_to_company(
                company_id=company_id,
                product_id=item["product_id"],
                require_active=not allow_inactive_products,
            )

        try:
            warehouse = Warehouse.objects.using("inventory").select_for_update().get(
                id=warehouse_id, company_id=company_id, is_active=True
            )
        except Warehouse.DoesNotExist:
            raise ValidationError("Warehouse not found or inactive.")

        movements = []
        for item in normalized_items:
            balance, _ = StockBalance.objects.using("inventory").get_or_create(
                company_id=company_id,
                warehouse=warehouse,
                product_id=item["product_id"],
                defaults={"quantity": Decimal("0.000"), "minimum_stock": Decimal("0.000")},
            )
            balance = StockBalance.objects.using("inventory").select_for_update().get(pk=balance.pk)
            before = balance.quantity
            after = before + item["quantity"]
            balance.quantity = after
            balance.save(using="inventory", update_fields=["quantity", "updated_at"])
            movement = StockMovement.objects.using("inventory").create(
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

        return operation, movements, True
