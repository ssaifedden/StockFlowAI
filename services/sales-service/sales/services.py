from decimal import Decimal, ROUND_HALF_UP

MONEY_QUANTUM = Decimal('0.01')


def calculate_order_totals(items, discount=Decimal('0.00')):
    # Round each line to the currency precision before summing. This keeps
    # the order subtotal consistent with the stored SalesOrderItem subtotals.
    subtotal = sum(
        (
            (item['quantity'] * item['unit_price']).quantize(
                MONEY_QUANTUM,
                rounding=ROUND_HALF_UP
            )
            for item in items
        ),
        Decimal('0.00')
    )

    discount = discount.quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP)
    if discount < 0:
        raise ValueError("Discount cannot be negative.")

    if discount > subtotal:
        raise ValueError("Discount cannot exceed subtotal.")

    total = (subtotal - discount).quantize(
        MONEY_QUANTUM,
        rounding=ROUND_HALF_UP
    )

    return {
        'subtotal': subtotal,
        'discount': discount,
        'total': total,
    }


def calculate_invoice_tax(lines, discount):
    """VAT per line on the net amount after the order discount.

    ``lines`` is a list of ``(subtotal_ht, tax_rate_percent)``. The order-level
    discount is spread over the lines in proportion to their amount (the last
    line takes the rounding remainder), so VAT is charged on what the customer
    actually pays. Returns ``(tax_amounts, tax_total)``; the same rule is used
    by the Purchases service.
    """
    subtotal = sum((amount for amount, _ in lines), Decimal("0.00"))
    remaining = discount
    amounts = []
    for index, (amount, rate) in enumerate(lines):
        rate = Decimal(str(rate or "0"))
        if rate < 0 or rate > 100:
            raise ValueError("Tax rate must be between 0 and 100.")
        if index == len(lines) - 1:
            allocated = remaining
        elif subtotal:
            allocated = min((discount * amount / subtotal).quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP), remaining)
        else:
            allocated = Decimal("0.00")
        remaining -= allocated
        amounts.append(((amount - allocated) * rate / Decimal("100")).quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP))
    return amounts, sum(amounts, Decimal("0.00"))


def tax_breakdown(items):
    """Group invoice lines by VAT rate: [{rate, base, tax}] for display."""
    groups = {}
    for item in items:
        rate = Decimal(str(item.tax_rate))
        group = groups.setdefault(rate, {"rate": rate, "base": Decimal("0.00"), "tax": Decimal("0.00")})
        group["base"] += Decimal(str(item.subtotal))
        group["tax"] += Decimal(str(item.tax_amount))
    return [groups[rate] for rate in sorted(groups)]


def validate_order_transition(current_status, new_status):
    allowed_transitions = {
        'DRAFT': ['CONFIRMATION_PENDING', 'CANCELLED'],
        'CONFIRMATION_PENDING': ['CONFIRMED'],
        'CONFIRMED': ['CANCELLATION_PENDING'],
        'CANCELLATION_PENDING': ['CANCELLED'],
        'CANCELLED': [],
    }

    if new_status not in allowed_transitions.get(current_status, []):
        raise ValueError(
            f"Cannot change order status from "
            f"{current_status} to {new_status}."
        )

    return True
