"""Event handlers that keep the AI projections up to date.

Called by the shared ``eventing`` consumer (one Inbox row per event, so each
event is applied once) and by ``backfill_ai_from_reporting`` for history.
"""
from datetime import datetime, timezone
from decimal import Decimal

from django.db.models import F

from .models import DemandEvent, PurchaseLine, ReceiptSample

SALES_CONFIRM = "-confirm-"
SALES_CANCEL = "-cancel-"


def _occurred_at(envelope):
    raw = envelope.get("occurred_at")
    if not raw:
        return datetime.now(timezone.utc)
    value = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _items(payload):
    for item in payload.get("items") or []:
        yield int(item["product_id"]), Decimal(str(item["quantity"])), item


def _stock_demand(payload, envelope, sign):
    key = str(payload.get("idempotency_key") or "")
    if not key.startswith("sales-order-"):
        return  # receipts, transfers, adjustments are not customer demand
    if sign > 0 and SALES_CONFIRM not in key:
        return
    if sign < 0 and SALES_CANCEL not in key:
        return
    occurred_at = _occurred_at(envelope)
    DemandEvent.objects.bulk_create(
        [
            DemandEvent(
                company_id=int(payload["company_id"]),
                product_id=product_id,
                warehouse_id=payload.get("warehouse_id"),
                quantity=quantity * sign,
                occurred_at=occurred_at,
                source_key=key[:120],
            )
            for product_id, quantity, _ in _items(payload)
        ]
    )


def _order_approved(payload, envelope):
    company_id = int(payload["company_id"])
    lines = {}
    for product_id, quantity, item in _items(payload):
        line = lines.setdefault(product_id, {"quantity": Decimal("0"), "unit_cost": Decimal("0")})
        line["quantity"] += quantity
        line["unit_cost"] = Decimal(str(item.get("unit_cost") or 0))
    for product_id, line in lines.items():
        PurchaseLine.objects.update_or_create(
            company_id=company_id,
            order_id=int(payload["order_id"]),
            product_id=product_id,
            defaults={
                "supplier_id": int(payload["supplier_id"]),
                "quantity": line["quantity"],
                "unit_cost": line["unit_cost"],
                "approved_at": _occurred_at(envelope),
                "status": PurchaseLine.Status.OPEN,
            },
        )


def _order_cancelled(payload, envelope):
    PurchaseLine.objects.filter(company_id=int(payload["company_id"]), order_id=int(payload["order_id"])).update(
        status=PurchaseLine.Status.CANCELLED
    )


def _goods_received(payload, envelope):
    company_id = int(payload["company_id"])
    order_id = int(payload["order_id"])
    for product_id, quantity, _ in _items(payload):
        PurchaseLine.objects.filter(company_id=company_id, order_id=order_id, product_id=product_id).update(
            received_quantity=F("received_quantity") + quantity
        )
    PurchaseLine.objects.filter(
        company_id=company_id, order_id=order_id, received_quantity__gte=F("quantity")
    ).exclude(status=PurchaseLine.Status.CANCELLED).update(status=PurchaseLine.Status.CLOSED)

    line = PurchaseLine.objects.filter(company_id=company_id, order_id=order_id).first()
    if line is not None and payload.get("receipt_id") is not None:
        ReceiptSample.objects.get_or_create(
            company_id=company_id,
            receipt_id=int(payload["receipt_id"]),
            defaults={
                "supplier_id": line.supplier_id,
                "order_id": order_id,
                "approved_at": line.approved_at,
                "received_at": _occurred_at(envelope),
            },
        )


HANDLERS = {
    "inventory.stock_out.completed": lambda p, e: _stock_demand(p, e, +1),
    "inventory.stock_in.completed": lambda p, e: _stock_demand(p, e, -1),
    "purchases.order.approved": _order_approved,
    "purchases.order.cancelled": _order_cancelled,
    "purchases.goods_receipt.completed": _goods_received,
}
EVENT_TYPES = tuple(HANDLERS)


def handle_event(event_type, payload, envelope):
    handler = HANDLERS.get(event_type)
    if handler is None:
        return
    if payload.get("company_id") is None:
        raise ValueError(f"Event {event_type!r} is missing payload.company_id")
    handler(payload, envelope)
