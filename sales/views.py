from django.db import transaction
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import generics, filters, status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from accounts.permissions import RolePermissionRequiredMixin
from inventory.models import StockOperation, Warehouse
from inventory.services import stock_out_many, stock_in_many
from .models import SalesOrder, SalesOrderItem
from .serializers import SalesOrderSerializer
from .services import validate_order_transition


class SalesOrderListCreateAPIView(RolePermissionRequiredMixin, generics.ListCreateAPIView):
    serializer_class = SalesOrderSerializer
    permission_map = {
        "read": "VIEW_SALES",
        "write": "MANAGE_SALES",
    }

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["company_id"] = self.request.user.company_id
        return context

    filter_backends = [filters.SearchFilter]
    search_fields = ["order_number", "status"]

    def get_queryset(self):
        return SalesOrder.objects.using("sales").filter(
            company_id=self.request.user.company_id
        ).prefetch_related("items").order_by("-created_at")

    def perform_create(self, serializer):
        serializer.save(
            company_id=self.request.user.company_id,
            created_by=self.request.user.id,
        )


class SalesOrderDetailAPIView(RolePermissionRequiredMixin, generics.RetrieveUpdateDestroyAPIView):
    serializer_class = SalesOrderSerializer
    permission_map = {
        "read": "VIEW_SALES",
        "write": "MANAGE_SALES",
    }

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["company_id"] = self.request.user.company_id
        return context

    def get_queryset(self):
        return SalesOrder.objects.using("sales").filter(
            company_id=self.request.user.company_id
        ).prefetch_related("items")

    def perform_destroy(self, instance):
        # Re-read and lock the order inside the Sales transaction. The
        # instance passed by DRF may be stale if confirmation started after
        # get_object() but before deletion.
        with transaction.atomic(using="sales"):
            locked = SalesOrder.objects.using("sales").select_for_update().get(
                pk=instance.pk,
                company_id=self.request.user.company_id,
            )
            if locked.status != SalesOrder.Status.DRAFT:
                raise ValidationError("Only draft orders can be deleted.")
            locked.delete(using="sales")


class SalesOrderStatusAPIView(RolePermissionRequiredMixin, generics.GenericAPIView):
    """Coordinate sales-order lifecycle changes with inventory as a retryable saga."""

    serializer_class = SalesOrderSerializer
    target_status = None
    permission_map = {"write": "MANAGE_SALES"}

    def get_queryset(self):
        return SalesOrder.objects.using("sales").filter(
            company_id=self.request.user.company_id
        )

    @staticmethod
    def _items_for_inventory(order):
        return list(
            SalesOrderItem.objects.using("sales")
            .filter(order_id=order.pk)
            .order_by("product_id")
            .values("product_id", "quantity")
        )

    @staticmethod
    def _operation_warehouse_id(*, company_id, idempotency_key):
        operation = StockOperation.objects.using("inventory").filter(
            company_id=company_id,
            idempotency_key=idempotency_key,
        ).first()
        if operation is None:
            return None
        movement = operation.movements.using("inventory").order_by("id").first()
        return movement.warehouse_id if movement else None

    def _confirm_order(self, order, company_id, user_id):
        operation_key = f"sales-order-{order.pk}-confirm-v1"
        warehouse_id = self._operation_warehouse_id(
            company_id=company_id,
            idempotency_key=operation_key,
        )
        if warehouse_id is None:
            warehouse = Warehouse.objects.using("inventory").filter(
                company_id=company_id,
                is_default=True,
                is_active=True,
            ).first()
            if warehouse is None:
                raise ValidationError({
                    "inventory": "No active default warehouse is configured for this company."
                })
            warehouse_id = warehouse.pk

        try:
            stock_out_many(
                company_id=company_id,
                warehouse_id=warehouse_id,
                items=self._items_for_inventory(order),
                idempotency_key=operation_key,
                created_by=user_id,
                reference=f"SO-{order.pk}-CONFIRM",
                notes=f"Stock deduction for sales order {order.order_number}",
            )
        except DjangoValidationError as exc:
            raise ValidationError({"inventory": exc.messages})

        with transaction.atomic(using="sales"):
            locked = SalesOrder.objects.using("sales").select_for_update().get(
                pk=order.pk, company_id=company_id
            )
            if locked.status == SalesOrder.Status.CONFIRMATION_PENDING:
                locked.status = SalesOrder.Status.CONFIRMED
                locked.save(using="sales", update_fields=["status", "updated_at"])
            return locked

    def _cancel_order(self, order, company_id, user_id):
        if order.status == SalesOrder.Status.DRAFT:
            order.status = SalesOrder.Status.CANCELLED
            order.save(using="sales", update_fields=["status", "updated_at"])
            return order

        confirm_key = f"sales-order-{order.pk}-confirm-v1"
        warehouse_id = self._operation_warehouse_id(
            company_id=company_id,
            idempotency_key=confirm_key,
        )
        if warehouse_id is None:
            raise ValidationError({
                "inventory": "Cannot restore stock: the original stock deduction was not found."
            })

        try:
            stock_in_many(
                company_id=company_id,
                warehouse_id=warehouse_id,
                items=self._items_for_inventory(order),
                idempotency_key=f"sales-order-{order.pk}-cancel-v1",
                created_by=user_id,
                reference=f"SO-{order.pk}-CANCEL",
                notes=f"Stock restoration for cancelled sales order {order.order_number}",
                allow_inactive_products=True,
            )
        except DjangoValidationError as exc:
            raise ValidationError({"inventory": exc.messages})

        with transaction.atomic(using="sales"):
            locked = SalesOrder.objects.using("sales").select_for_update().get(
                pk=order.pk, company_id=company_id
            )
            if locked.status == SalesOrder.Status.CANCELLATION_PENDING:
                locked.status = SalesOrder.Status.CANCELLED
                locked.save(using="sales", update_fields=["status", "updated_at"])
            return locked

    def post(self, request, *args, **kwargs):
        company_id = request.user.company_id
        with transaction.atomic(using="sales"):
            order = SalesOrder.objects.using("sales").select_for_update().get(
                pk=self.get_object().pk,
                company_id=company_id,
            )

            if self.target_status == SalesOrder.Status.CONFIRMED:
                if order.status == SalesOrder.Status.DRAFT:
                    order.status = SalesOrder.Status.CONFIRMATION_PENDING
                    order.save(using="sales", update_fields=["status", "updated_at"])
                elif order.status != SalesOrder.Status.CONFIRMATION_PENDING:
                    raise ValidationError({
                        "status": f"Cannot confirm an order in {order.status} status."
                    })

            elif self.target_status == SalesOrder.Status.CANCELLED:
                if order.status == SalesOrder.Status.DRAFT:
                    order.status = SalesOrder.Status.CANCELLED
                    order.save(using="sales", update_fields=["status", "updated_at"])
                    return Response(self.get_serializer(order).data, status=status.HTTP_200_OK)
                if order.status == SalesOrder.Status.CONFIRMED:
                    order.status = SalesOrder.Status.CANCELLATION_PENDING
                    order.save(using="sales", update_fields=["status", "updated_at"])
                elif order.status != SalesOrder.Status.CANCELLATION_PENDING:
                    raise ValidationError({
                        "status": f"Cannot cancel an order in {order.status} status."
                    })

        if self.target_status == SalesOrder.Status.CONFIRMED:
            order = self._confirm_order(order, company_id, request.user.id)
        else:
            order = self._cancel_order(order, company_id, request.user.id)

        return Response(self.get_serializer(order).data, status=status.HTTP_200_OK)


class SalesOrderConfirmAPIView(SalesOrderStatusAPIView):
    target_status = SalesOrder.Status.CONFIRMED


class SalesOrderCancelAPIView(SalesOrderStatusAPIView):
    target_status = SalesOrder.Status.CANCELLED
