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
