
from decimal import Decimal


def calculate_order_totals(items, discount=Decimal('0.00')):

    subtotal = sum(
        (
            item['quantity'] * item['unit_price']
            for item in items
        ),
        Decimal('0.00')
    )

    if discount < 0:
        raise ValueError("Discount cannot be negative.")

    if discount > subtotal:
        raise ValueError("Discount cannot exceed subtotal.")

    total = subtotal - discount

    return {
        'subtotal': subtotal,
        'discount': discount,
        'total': total,
    }


def validate_order_transition(current_status, new_status):

    allowed_transitions = {
        'DRAFT': ['CONFIRMED', 'CANCELLED'],
        'CONFIRMED': ['CANCELLED'],
        'CANCELLED': [],
    }

    if new_status not in allowed_transitions.get(current_status, []):
        raise ValueError(
            f"Cannot change order status from "
            f"{current_status} to {new_status}."
        )

    return True
