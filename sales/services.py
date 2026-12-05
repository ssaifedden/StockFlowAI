from decimal import Decimal, ROUND_HALF_UP

MONEY_QUANTUM = Decimal('0.01')


def calculate_order_totals(items, discount=Decimal('0.00')):
    """Calculate HT, allocated line VAT and TTC using immutable line rates."""
    line_bases = [
        (item['quantity'] * item['unit_price']).quantize(
            MONEY_QUANTUM, rounding=ROUND_HALF_UP
        )
        for item in items
    ]
    subtotal = sum(line_bases, Decimal('0.00'))
    discount = discount.quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP)
    if discount < 0:
        raise ValueError("Discount cannot be negative.")
    if discount > subtotal:
        raise ValueError("Discount cannot exceed subtotal.")

    remaining_discount = discount
    calculated_lines = []
    tax_total = Decimal('0.00')
    for index, (item, base) in enumerate(zip(items, line_bases)):
        if index == len(items) - 1:
            line_discount = remaining_discount
        elif subtotal:
            line_discount = (discount * base / subtotal).quantize(
                MONEY_QUANTUM, rounding=ROUND_HALF_UP
            )
            line_discount = min(line_discount, remaining_discount)
        else:
            line_discount = Decimal('0.00')
        remaining_discount -= line_discount
        taxable_base = base - line_discount
        rate = Decimal(str(item.get('tax_rate', '0.00')))
        if not rate.is_finite() or rate < 0 or rate > 100:
            raise ValueError("VAT rate must be between 0 and 100 percent.")
        tax_amount = (taxable_base * rate / Decimal('100')).quantize(
            MONEY_QUANTUM, rounding=ROUND_HALF_UP
        )
        tax_total += tax_amount
        calculated_lines.append({
            'tax_rate': rate,
            'tax_amount': tax_amount,
            'line_discount': line_discount,
        })

    total = (subtotal - discount + tax_total).quantize(
        MONEY_QUANTUM, rounding=ROUND_HALF_UP
    )
    return {
        'subtotal': subtotal,
        'discount': discount,
        'tax_total': tax_total,
        'total': total,
        'line_tax': calculated_lines,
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
