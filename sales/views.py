from django.db import transaction
from django.utils.dateparse import parse_date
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



def _sales_positive_int_filter(query_params, name):
    raw_value = query_params.get(name)
    if raw_value in (None, ""):
        return None
    try:
        value = int(raw_value)
    except (TypeError, ValueError):
        raise ValidationError({name: "A valid integer is required."})
    if value < 1:
        raise ValidationError({name: "Value must be greater than zero."})
    return value


def _sales_date_filter(query_params, name):
    raw_value = query_params.get(name)
    if raw_value in (None, ""):
        return None
    value = parse_date(raw_value)
    if value is None:
        raise ValidationError({name: "Use the YYYY-MM-DD date format."})
    return value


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
        queryset = SalesOrder.objects.using("sales").filter(
            company_id=self.request.user.company_id
        ).prefetch_related("items").order_by("-created_at")

        params = self.request.query_params
        status_value = params.get("status")
        if status_value:
            valid_statuses = {choice for choice, _label in SalesOrder.Status.choices}
            if status_value not in valid_statuses:
                raise ValidationError({"status": "Unsupported sales order status."})
            queryset = queryset.filter(status=status_value)

        customer_id = _sales_positive_int_filter(params, "customer_id")
        date_from = _sales_date_filter(params, "date_from")
        date_to = _sales_date_filter(params, "date_to")
        if date_from and date_to and date_from > date_to:
            raise ValidationError({"date_to": "Must be on or after date_from."})
        if customer_id is not None:
            queryset = queryset.filter(customer_id=customer_id)
        if date_from:
            queryset = queryset.filter(created_at__date__gte=date_from)
        if date_to:
            queryset = queryset.filter(created_at__date__lte=date_to)
        return queryset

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
