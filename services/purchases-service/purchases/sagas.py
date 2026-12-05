from datetime import timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from eventing.models import SagaExecution, SagaStep, enqueue_event
from .integrations import inventory_stock_many
from .models import GoodsReceipt, PurchaseOrder, PurchaseOrderItem, SupplierReturn


MAX_ATTEMPTS = 12


def create_purchase_saga(*, saga_type, aggregate_type, aggregate_id, company_id, idempotency_key, payload):
    saga, _ = SagaExecution.objects.get_or_create(
        idempotency_key=idempotency_key,
        defaults={
            "saga_type": saga_type,
            "aggregate_type": aggregate_type,
            "aggregate_id": str(aggregate_id),
            "company_id": company_id,
            "payload": payload,
        },
    )
    return saga


def _inventory_request(saga):
    payload = saga.payload
    if saga.saga_type == "purchases.goods_receipt":
        receipt = GoodsReceipt.objects.prefetch_related("items").get(
            pk=payload["receipt_id"], company_id=saga.company_id
        )
        if receipt.status == GoodsReceipt.Status.COMPLETED:
            return None, receipt
        totals = {}
        for item in receipt.items.all():
            totals[item.product_id] = totals.get(item.product_id, 0) + item.quantity
        items = [{"product_id": pid, "quantity": str(qty)} for pid, qty in sorted(totals.items())]
        return {
            "direction": "IN", "company_id": saga.company_id,
            "warehouse_id": receipt.warehouse_id, "items": items,
            "idempotency_key": payload["inventory_key"],
            "created_by": payload.get("user_id"),
            "reference": f"PURCHASE:{receipt.order.order_number}:{receipt.request_hash[:16]}",
            "notes": f"Goods receipt for purchase order {receipt.order.order_number}",
        }, receipt
    if saga.saga_type == "purchases.supplier_return":
        supplier_return = SupplierReturn.objects.prefetch_related("items").get(
            pk=payload["return_id"], company_id=saga.company_id
        )
        if supplier_return.status == SupplierReturn.Status.COMPLETED:
            return None, supplier_return
        totals = {}
        for item in supplier_return.items.all():
            totals[item.product_id] = totals.get(item.product_id, 0) + item.quantity
        items = [{"product_id": pid, "quantity": str(qty)} for pid, qty in sorted(totals.items())]
        return {
            "direction": "OUT", "company_id": saga.company_id,
            "warehouse_id": supplier_return.warehouse_id, "items": items,
            "idempotency_key": payload["inventory_key"],
            "created_by": payload.get("user_id"),
            "reference": f"SUPPLIER-RETURN:{supplier_return.return_number}:{supplier_return.request_hash[:16]}",
            "notes": supplier_return.reason,
        }, supplier_return
    raise ValueError(f"Unsupported purchases saga type: {saga.saga_type}")


def _complete_saga(saga, aggregate):
    now = timezone.now()
    if saga.saga_type == "purchases.goods_receipt":
        receipt = GoodsReceipt.objects.select_for_update().get(pk=aggregate.pk)
        if receipt.status != GoodsReceipt.Status.COMPLETED:
            order = PurchaseOrder.objects.select_for_update().get(pk=receipt.order_id)
            receipt_items = list(receipt.items.all())
            line_ids = [item.purchase_order_item_id for item in receipt_items]
            lines = {
                line.pk: line for line in PurchaseOrderItem.objects.select_for_update().filter(
                    order_id=order.pk, pk__in=line_ids
                )
            }
            for item in receipt_items:
                line = lines[item.purchase_order_item_id]
                # Receipt is applied exactly once because receipt status changes in this transaction.
                line.received_quantity += item.quantity
                line.save(update_fields=["received_quantity"])
            all_lines = list(order.items.all())
            order.status = (
                PurchaseOrder.Status.RECEIVED
                if all(line.received_quantity == line.quantity for line in all_lines)
                else PurchaseOrder.Status.PARTIALLY_RECEIVED
            )
            order.save(update_fields=["status", "updated_at"])
            receipt.status = GoodsReceipt.Status.COMPLETED
            receipt.save(update_fields=["status"])
            stock_items = [
                {"product_id": item["product_id"], "quantity": str(item["quantity"])}
                for item in _inventory_request_for_receipt(receipt)
            ]
            enqueue_event(
                aggregate_type="GoodsReceipt", aggregate_id=receipt.pk,
                event_type="purchases.goods_receipt.completed",
                payload={
                    "company_id": receipt.company_id, "order_id": order.pk,
                    "receipt_id": receipt.pk, "warehouse_id": receipt.warehouse_id,
                    "items": stock_items,
                },
            )
    else:
        supplier_return = SupplierReturn.objects.select_for_update().get(pk=aggregate.pk)
        if supplier_return.status != SupplierReturn.Status.COMPLETED:
            supplier_return.status = SupplierReturn.Status.COMPLETED
            supplier_return.save(update_fields=["status"])
            enqueue_event(
                aggregate_type="SupplierReturn", aggregate_id=supplier_return.pk,
                event_type="purchases.supplier_return.completed",
                payload={
                    "company_id": supplier_return.company_id,
                    "order_id": supplier_return.order_id,
                    "return_id": supplier_return.pk,
                    "status": supplier_return.status,
                },
            )
    saga.status = SagaExecution.Status.COMPLETED
    saga.completed_at = now
    saga.lease_expires_at = None
    saga.next_attempt_at = None
    saga.last_error = ""
    saga.save(update_fields=["status", "completed_at", "lease_expires_at", "next_attempt_at", "last_error", "updated_at"])


def _inventory_request_for_receipt(receipt):
    totals = {}
    for item in receipt.items.all():
        totals[item.product_id] = totals.get(item.product_id, 0) + item.quantity
    return [{"product_id": pid, "quantity": str(qty)} for pid, qty in sorted(totals.items())]


def execute_purchase_saga(idempotency_key):
    now = timezone.now()
    with transaction.atomic():
        saga = SagaExecution.objects.select_for_update().get(idempotency_key=idempotency_key)
        if saga.status == SagaExecution.Status.COMPLETED:
            return saga
        if saga.status == SagaExecution.Status.FAILED:
            return saga
        # Enforce backoff here as well as in the worker query so direct calls
        # and duplicate workers cannot bypass a scheduled retry delay.
        if saga.next_attempt_at and saga.next_attempt_at > now:
            return saga
        if saga.lease_expires_at and saga.lease_expires_at > now:
            return saga
        saga.status = SagaExecution.Status.RUNNING
        saga.attempts += 1
        saga.lease_expires_at = now + timedelta(minutes=5)
        saga.save(update_fields=["status", "attempts", "lease_expires_at", "updated_at"])
        step, _ = SagaStep.objects.get_or_create(
            saga=saga, step_key="inventory.stock_mutation",
            defaults={"request_payload": {"idempotency_key": saga.payload["inventory_key"]}},
        )
        step.status = SagaStep.Status.RUNNING
        step.attempts += 1
        step.started_at = now
        step.save(update_fields=["status", "attempts", "started_at"])
    try:
        request_payload, aggregate = _inventory_request(saga)
        if request_payload is not None:
            result = inventory_stock_many(**request_payload)
        else:
            result = {"already_completed": True}
        with transaction.atomic():
            saga = SagaExecution.objects.select_for_update().get(pk=saga.pk)
            step = SagaStep.objects.select_for_update().get(saga=saga, step_key="inventory.stock_mutation")
            step.status = SagaStep.Status.COMPLETED
            step.response_payload = result if isinstance(result, dict) else {"result": str(result)}
            step.completed_at = timezone.now()
            step.last_error = ""
            step.save(update_fields=["status", "response_payload", "completed_at", "last_error"])
            _complete_saga(saga, aggregate)
    except Exception as exc:
        with transaction.atomic():
            saga = SagaExecution.objects.select_for_update().get(pk=saga.pk)
            step = SagaStep.objects.select_for_update().get(saga=saga, step_key="inventory.stock_mutation")
            step.status = SagaStep.Status.FAILED
            step.last_error = str(exc)[:4000]
            step.save(update_fields=["status", "last_error"])
            saga.last_error = str(exc)[:4000]
            saga.lease_expires_at = None
            if saga.attempts >= MAX_ATTEMPTS:
                saga.status = SagaExecution.Status.FAILED
                saga.next_attempt_at = None
            else:
                saga.status = SagaExecution.Status.RETRY
                saga.next_attempt_at = timezone.now() + timedelta(seconds=min(5 * (2 ** (saga.attempts - 1)), 3600))
            saga.save(update_fields=["status", "last_error", "lease_expires_at", "next_attempt_at", "updated_at"])
    return SagaExecution.objects.get(idempotency_key=idempotency_key)


def process_due_purchase_sagas(batch_size=50):
    now = timezone.now()
    ids = list(
        SagaExecution.objects.filter(
            saga_type__in=["purchases.goods_receipt", "purchases.supplier_return"]
        ).filter(
            Q(status=SagaExecution.Status.PENDING)
            | Q(status=SagaExecution.Status.RETRY, next_attempt_at__lte=now)
            | Q(status=SagaExecution.Status.RUNNING, lease_expires_at__lte=now)
        ).order_by("created_at").values_list("idempotency_key", flat=True)[:batch_size]
    )
    return [execute_purchase_saga(key) for key in ids]
