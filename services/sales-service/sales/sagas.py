import logging
from datetime import timedelta

from django.db import transaction, models
from django.utils import timezone

from eventing.models import SagaExecution, SagaStep, enqueue_event
from .integrations import (
    inventory_default_warehouse,
    inventory_stock_many,
    inventory_stock_operation,
)
from .models import SalesOrder, SalesOrderItem

logger = logging.getLogger(__name__)
MAX_ATTEMPTS = 12
LEASE_SECONDS = 120


def start_sales_order_saga(*, order, company_id, user_id, action):
    if action not in {"CONFIRM", "CANCEL"}:
        raise ValueError("Unsupported sales order saga action.")
    key = f"sales-order-{order.pk}-{action.lower()}-v1"
    saga, _ = SagaExecution.objects.get_or_create(
        idempotency_key=key,
        defaults={
            "saga_type": f"sales.order.{action.lower()}",
            "aggregate_type": "SalesOrder",
            "aggregate_id": str(order.pk),
            "company_id": company_id,
            "payload": {"order_id": order.pk, "company_id": company_id, "user_id": user_id, "action": action},
        },
    )
    if saga.status == SagaExecution.Status.FAILED:
        saga.status = SagaExecution.Status.RETRY
        saga.attempts = 0
        saga.next_attempt_at = None
        saga.last_error = ""
        saga.save(update_fields=["status", "attempts", "next_attempt_at", "last_error", "updated_at"])
    return saga


def execute_sales_order_saga(saga_id):
    now = timezone.now()
    with transaction.atomic():
        saga = SagaExecution.objects.select_for_update().get(pk=saga_id)
        if saga.status == SagaExecution.Status.COMPLETED or saga.status == SagaExecution.Status.FAILED:
            return saga
        if saga.status == SagaExecution.Status.RUNNING and saga.lease_expires_at and saga.lease_expires_at > now:
            return saga
        if saga.next_attempt_at and saga.next_attempt_at > now:
            return saga
        saga.status = SagaExecution.Status.RUNNING
        saga.attempts += 1
        saga.lease_expires_at = now + timedelta(seconds=LEASE_SECONDS)
        saga.next_attempt_at = None
        saga.save(update_fields=["status", "attempts", "lease_expires_at", "next_attempt_at", "updated_at"])
        step, _ = SagaStep.objects.get_or_create(
            saga=saga,
            step_key="inventory.stock_mutation",
            defaults={"request_payload": saga.payload},
        )
        step.status = SagaStep.Status.RUNNING
        step.attempts += 1
        step.started_at = now
        step.last_error = ""
        step.save(update_fields=["status", "attempts", "started_at", "last_error"])

    payload = saga.payload
    order_id = int(payload["order_id"])
    company_id = int(payload["company_id"])
    user_id = payload.get("user_id")
    action = payload["action"]
    try:
        order = SalesOrder.objects.get(pk=order_id, company_id=company_id)
        if action == "CONFIRM":
            if order.status == SalesOrder.Status.CONFIRMED:
                result = {"already_completed": True}
            else:
                if order.status != SalesOrder.Status.CONFIRMATION_PENDING:
                    raise RuntimeError(f"Order is not confirmation-pending: {order.status}")
                inventory_key = f"sales-order-{order.pk}-confirm-v1"
                operation = inventory_stock_operation(company_id, inventory_key)
                warehouse_id = operation.get("warehouse_id") if operation.get("found") else None
                if warehouse_id is None:
                    warehouse = inventory_default_warehouse(company_id)
                    warehouse_id = warehouse.get("warehouse_id")
                if not warehouse_id:
                    raise RuntimeError("No active default warehouse is configured.")
                items = list(
                    SalesOrderItem.objects.filter(order_id=order.pk)
                    .order_by("product_id").values("product_id", "quantity")
                )
                result = inventory_stock_many(
                    direction="OUT", company_id=company_id, warehouse_id=warehouse_id,
                    items=items, idempotency_key=inventory_key, created_by=user_id,
                    reference=f"SO-{order.pk}-CONFIRM",
                    notes=f"Stock deduction for sales order {order.order_number}",
                )
                with transaction.atomic():
                    order = SalesOrder.objects.select_for_update().get(pk=order.pk, company_id=company_id)
                    if order.status == SalesOrder.Status.CONFIRMATION_PENDING:
                        order.status = SalesOrder.Status.CONFIRMED
                        order.save(update_fields=["status", "updated_at"])
                        enqueue_event(
                            aggregate_type="SalesOrder", aggregate_id=order.pk,
                            event_type="sales.order.confirmed",
                            payload={"company_id": company_id, "order_id": order.pk, "status": order.status},
                        )
        elif action == "CANCEL":
            if order.status == SalesOrder.Status.CANCELLED:
                result = {"already_completed": True}
            else:
                if order.status != SalesOrder.Status.CANCELLATION_PENDING:
                    raise RuntimeError(f"Order is not cancellation-pending: {order.status}")
                confirm_key = f"sales-order-{order.pk}-confirm-v1"
                confirmation = inventory_stock_operation(company_id, confirm_key)
                if not confirmation.get("found"):
                    raise RuntimeError("Original stock deduction is missing; automatic compensation is unsafe.")
                warehouse_id = confirmation.get("warehouse_id")
                items = list(
                    SalesOrderItem.objects.filter(order_id=order.pk)
                    .order_by("product_id").values("product_id", "quantity")
                )
                result = inventory_stock_many(
                    direction="IN", company_id=company_id, warehouse_id=warehouse_id,
                    items=items, idempotency_key=f"sales-order-{order.pk}-cancel-v1",
                    created_by=user_id, reference=f"SO-{order.pk}-CANCEL",
                    notes=f"Stock restoration for cancelled sales order {order.order_number}",
                    allow_inactive_products=True,
                )
                with transaction.atomic():
                    order = SalesOrder.objects.select_for_update().get(pk=order.pk, company_id=company_id)
                    if order.status == SalesOrder.Status.CANCELLATION_PENDING:
                        order.status = SalesOrder.Status.CANCELLED
                        order.save(update_fields=["status", "updated_at"])
                        enqueue_event(
                            aggregate_type="SalesOrder", aggregate_id=order.pk,
                            event_type="sales.order.cancelled",
                            payload={"company_id": company_id, "order_id": order.pk, "status": order.status},
                        )
        else:
            raise RuntimeError(f"Unknown sales saga action: {action}")

        with transaction.atomic():
            saga = SagaExecution.objects.select_for_update().get(pk=saga_id)
            step = SagaStep.objects.select_for_update().get(saga=saga, step_key="inventory.stock_mutation")
            step.status = SagaStep.Status.COMPLETED
            step.response_payload = result if isinstance(result, dict) else {"result": str(result)}
            step.completed_at = timezone.now()
            step.save(update_fields=["status", "response_payload", "completed_at"])
            saga.status = SagaExecution.Status.COMPLETED
            saga.completed_at = timezone.now()
            saga.lease_expires_at = None
            saga.last_error = ""
            saga.save(update_fields=["status", "completed_at", "lease_expires_at", "last_error", "updated_at"])
    except Exception as exc:
        logger.exception("Sales saga %s failed; it will be recovered by the saga worker.", saga_id)
        with transaction.atomic():
            saga = SagaExecution.objects.select_for_update().get(pk=saga_id)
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
    return SagaExecution.objects.get(pk=saga_id)


def process_due_sales_sagas(batch_size=50):
    # Backfill durable saga rows for orders that were already pending before
    # this orchestrator version was deployed.
    pending_orders = SalesOrder.objects.filter(
        status__in=[
            SalesOrder.Status.CONFIRMATION_PENDING,
            SalesOrder.Status.CANCELLATION_PENDING,
        ]
    ).order_by("updated_at", "pk")[:batch_size]
    for order in pending_orders:
        action = "CONFIRM" if order.status == SalesOrder.Status.CONFIRMATION_PENDING else "CANCEL"
        start_sales_order_saga(
            order=order, company_id=order.company_id, user_id=order.created_by, action=action
        )

    now = timezone.now()
    ids = list(
        SagaExecution.objects.filter(
            saga_type__in=["sales.order.confirm", "sales.order.cancel"],
        ).filter(
            models.Q(status__in=[SagaExecution.Status.PENDING, SagaExecution.Status.RETRY], next_attempt_at__isnull=True)
            | models.Q(status=SagaExecution.Status.RETRY, next_attempt_at__lte=now)
            | models.Q(status=SagaExecution.Status.RUNNING, lease_expires_at__lte=now)
        ).order_by("created_at").values_list("pk", flat=True)[:batch_size]
    )
    for saga_id in ids:
        execute_sales_order_saga(saga_id)
    return len(ids)
