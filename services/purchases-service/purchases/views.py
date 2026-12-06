from django.db import transaction, IntegrityError
from django.db.models import Sum
from decimal import ROUND_HALF_UP, Decimal
import hashlib
import json
from django.utils import timezone
from rest_framework import generics, serializers, status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view

from stockflow_common.permissions import RolePermissionRequiredMixin, HasRequiredPermission
from .sagas import create_purchase_saga, execute_purchase_saga
from eventing.models import enqueue_event
from .models import GoodsReceipt, GoodsReceiptItem, PurchaseOrder, PurchaseOrderItem, SupplierReturn, SupplierReturnItem, SupplierInvoiceDraft, SupplierInvoiceDraftLine
from .serializers import (
    DetailResponseSerializer,
    GoodsReceiptResponseSerializer,
    InvoiceMatchResponseSerializer,
    PurchaseOrderSerializer,
    ReviewedInvoiceLineSerializer,
    SupplierInvoiceDraftApproveConflictResponseSerializer,
    SupplierInvoiceDraftApproveResponseSerializer,
    SupplierInvoiceDraftCreateRequestSerializer,
    SupplierInvoiceDraftCreateResponseSerializer,
    SupplierInvoiceDraftLineSerializer,
    SupplierInvoiceDraftLinkOrderRequestSerializer,
    SupplierInvoiceDraftSerializer,
    SupplierReturnResponseSerializer,
)


def _purchase_order_event_payload(order):
    """Stable reporting snapshot emitted with purchase-order lifecycle events."""
    items = list(order.items.values(
        "product_id", "product_name", "sku", "quantity", "unit_cost", "tax_rate", "tax_amount", "subtotal"
    ))
    return {
        "company_id": order.company_id,
        "order_id": order.pk,
        "order_number": order.order_number,
        "supplier_id": order.supplier_id,
        "status": order.status,
        "order_date": order.order_date.isoformat(),
        "currency": order.currency,
        "subtotal": str(order.subtotal),
        "discount": str(order.discount),
        "tax_total": str(order.tax_total),
        "total": str(order.total),
        "items": [
            {
                **item,
                "quantity": str(item["quantity"]),
                "unit_cost": str(item["unit_cost"]),
                "tax_rate": str(item["tax_rate"]),
                "tax_amount": str(item["tax_amount"]),
                "subtotal": str(item["subtotal"]),
            }
            for item in items
        ],
    }


class HealthView(APIView):
    authentication_classes=[]
    permission_classes=[]
    def get(self,request):
        return Response({"service":"purchases-service","status":"ok"})



@extend_schema_view(
    get=extend_schema(
        summary="List purchase orders",
        parameters=[
            OpenApiParameter("status", OpenApiTypes.STR, enum=[value for value, _ in PurchaseOrder.Status.choices],
                             description="Only orders in this status."),
            OpenApiParameter("supplier_id", OpenApiTypes.INT, description="Only orders for this supplier."),
        ],
    ),
    post=extend_schema(summary="Create a draft purchase order"),
)
class PurchaseOrderListCreateAPIView(RolePermissionRequiredMixin, generics.ListCreateAPIView):
    serializer_class = PurchaseOrderSerializer
    permission_map = {"read": "VIEW_PURCHASES", "write": "MANAGE_PURCHASES"}

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["company_id"] = self.request.user.company_id
        context["token"]=(self.request.auth or {}).get("token") if isinstance(self.request.auth,dict) else None
        return context

    def perform_create(self, serializer):
        # Tenant ownership must come from the authenticated user, never the request body.
        serializer.save(
            company_id=self.request.user.company_id,
            created_by=self.request.user.id,
        )

    def get_queryset(self):
        queryset = PurchaseOrder.objects.filter(
            company_id=self.request.user.company_id
        ).prefetch_related("items")
        status_value = self.request.query_params.get("status")
        if status_value:
            valid = {value for value, _label in PurchaseOrder.Status.choices}
            if status_value not in valid:
                raise ValidationError({"status": "Unsupported purchase order status."})
            queryset = queryset.filter(status=status_value)
        supplier_id = self.request.query_params.get("supplier_id")
        if supplier_id:
            try:
                supplier_id = int(supplier_id)
                if supplier_id < 1:
                    raise ValueError
            except (TypeError, ValueError):
                raise ValidationError({"supplier_id": "A positive integer is required."})
            queryset = queryset.filter(supplier_id=supplier_id)
        return queryset


@extend_schema_view(
    get=extend_schema(summary="Get a purchase order"),
    put=extend_schema(summary="Replace a purchase order"),
    patch=extend_schema(summary="Update a purchase order"),
    delete=extend_schema(summary="Delete a draft purchase order"),
)
class PurchaseOrderDetailAPIView(RolePermissionRequiredMixin, generics.RetrieveUpdateDestroyAPIView):
    serializer_class = PurchaseOrderSerializer
    permission_map = {"read": "VIEW_PURCHASES", "write": "MANAGE_PURCHASES"}

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["company_id"] = self.request.user.company_id
        context["token"]=(self.request.auth or {}).get("token") if isinstance(self.request.auth,dict) else None
        return context

    def get_queryset(self):
        return PurchaseOrder.objects.filter(
            company_id=self.request.user.company_id
        ).prefetch_related("items")

    def perform_destroy(self, instance):
        with transaction.atomic():
            order = PurchaseOrder.objects.select_for_update().get(
                pk=instance.pk, company_id=self.request.user.company_id
            )
            if order.status != PurchaseOrder.Status.DRAFT:
                raise ValidationError("Only draft purchase orders can be deleted.")
            order.delete()


class PurchaseOrderSubmitAPIView(RolePermissionRequiredMixin, APIView):
    permission_map = {"write": "MANAGE_PURCHASES"}

    @extend_schema(summary="Submit a draft purchase order", request=None, responses={200: PurchaseOrderSerializer})
    def post(self, request, pk):
        with transaction.atomic():
            try:
                order = PurchaseOrder.objects.select_for_update().get(
                    pk=pk, company_id=request.user.company_id
                )
            except PurchaseOrder.DoesNotExist:
                from rest_framework.exceptions import NotFound
                raise NotFound("Purchase order not found.")
            if order.status != PurchaseOrder.Status.DRAFT:
                raise ValidationError({"status": "Only draft orders can be submitted."})
            if not order.items.exists():
                raise ValidationError({"items": "Cannot submit an empty purchase order."})
            order.status = PurchaseOrder.Status.SUBMITTED
            order.save(update_fields=["status", "updated_at"])
            enqueue_event(aggregate_type="PurchaseOrder",aggregate_id=order.pk,event_type="purchases.order.submitted",payload=_purchase_order_event_payload(order))
        return Response(PurchaseOrderSerializer(order).data, status=status.HTTP_200_OK)


class PurchaseOrderApproveAPIView(RolePermissionRequiredMixin, APIView):
    permission_map = {"write": "APPROVE_PURCHASES"}

    @extend_schema(summary="Approve a submitted purchase order", request=None, responses={200: PurchaseOrderSerializer})
    def post(self, request, pk):
        with transaction.atomic():
            try:
                order = PurchaseOrder.objects.select_for_update().get(
                    pk=pk, company_id=request.user.company_id
                )
            except PurchaseOrder.DoesNotExist:
                from rest_framework.exceptions import NotFound
                raise NotFound("Purchase order not found.")
            if order.status != PurchaseOrder.Status.SUBMITTED:
                raise ValidationError({"status": "Only submitted orders can be approved."})
            order.status = PurchaseOrder.Status.APPROVED
            order.approved_by = request.user.id
            order.approved_at = timezone.now()
            order.save(update_fields=["status", "approved_by", "approved_at", "updated_at"])
            enqueue_event(aggregate_type="PurchaseOrder",aggregate_id=order.pk,event_type="purchases.order.approved",payload=_purchase_order_event_payload(order))
        return Response(PurchaseOrderSerializer(order).data, status=status.HTTP_200_OK)



class PurchaseOrderCancelAPIView(RolePermissionRequiredMixin, APIView):
    permission_map = {"write": "MANAGE_PURCHASES"}

    @extend_schema(summary="Cancel a purchase order", request=None, responses={200: PurchaseOrderSerializer})
    def post(self, request, pk):
        with transaction.atomic():
            try:
                order = PurchaseOrder.objects.select_for_update().get(
                    pk=pk, company_id=request.user.company_id
                )
            except PurchaseOrder.DoesNotExist:
                from rest_framework.exceptions import NotFound
                raise NotFound("Purchase order not found.")

            cancellable = {
                PurchaseOrder.Status.DRAFT,
                PurchaseOrder.Status.SUBMITTED,
                PurchaseOrder.Status.APPROVED,
            }
            if order.status not in cancellable:
                raise ValidationError({
                    "status": "Only draft, submitted, or approved orders with no receipts can be cancelled."
                })
            order.status = PurchaseOrder.Status.CANCELLED
            order.save(update_fields=["status", "updated_at"])
            enqueue_event(aggregate_type="PurchaseOrder",aggregate_id=order.pk,event_type="purchases.order.cancelled",payload=_purchase_order_event_payload(order))
        return Response(PurchaseOrderSerializer(order).data, status=status.HTTP_200_OK)


class GoodsReceiptLineInputSerializer(serializers.Serializer):
    purchase_order_item_id = serializers.IntegerField(min_value=1)
    quantity = serializers.DecimalField(max_digits=14, decimal_places=3, min_value=Decimal("0.001"))


class GoodsReceiptInputSerializer(serializers.Serializer):
    warehouse_id = serializers.IntegerField(min_value=1)
    idempotency_key = serializers.CharField(max_length=70, allow_blank=False, trim_whitespace=True)
    items = GoodsReceiptLineInputSerializer(many=True, allow_empty=False)

    def validate_items(self, items):
        ids = [item["purchase_order_item_id"] for item in items]
        if len(ids) != len(set(ids)):
            raise serializers.ValidationError("A purchase order line may appear only once per receipt.")
        return items


class PurchaseOrderReceiveAPIView(RolePermissionRequiredMixin, APIView):
    """
    List or post supplier deliveries. Inventory is updated through its
    idempotent stock-in service; Purchases records the receipt and line quantities.
    """
    permission_map = {"read": "VIEW_PURCHASES", "write": "RECEIVE_PURCHASES"}

    @extend_schema(summary="List goods receipts of a purchase order", responses={200: GoodsReceiptResponseSerializer(many=True)})
    def get(self, request, pk):
        company_id = request.user.company_id
        if not PurchaseOrder.objects.filter(
            pk=pk, company_id=company_id
        ).exists():
            from rest_framework.exceptions import NotFound
            raise NotFound("Purchase order not found.")
        receipts = GoodsReceipt.objects.filter(
            order_id=pk, company_id=company_id
        ).prefetch_related("items").order_by("-received_at")
        return Response([
            self._receipt_data(receipt) for receipt in receipts
        ], status=status.HTTP_200_OK)

    @extend_schema(
        summary="Receive goods against a purchase order",
        description="Idempotent on idempotency_key. 200 when inventory is updated, 202 while the stock-in is still pending.",
        request=GoodsReceiptInputSerializer,
        responses={200: GoodsReceiptResponseSerializer, 202: GoodsReceiptResponseSerializer},
    )
    def post(self, request, pk):
        input_serializer = GoodsReceiptInputSerializer(data=request.data)
        input_serializer.is_valid(raise_exception=True)
        payload = input_serializer.validated_data
        company_id = request.user.company_id
        key_digest = hashlib.sha256(payload["idempotency_key"].encode("utf-8")).hexdigest()
        inventory_key = f"purchase-receipt-{company_id}-{key_digest[:40]}"

        with transaction.atomic():
            try:
                order = PurchaseOrder.objects.select_for_update().get(
                    pk=pk, company_id=company_id
                )
            except PurchaseOrder.DoesNotExist:
                from rest_framework.exceptions import NotFound
                raise NotFound("Purchase order not found.")

            request_lines = sorted(
                payload["items"], key=lambda row: row["purchase_order_item_id"]
            )
            hash_payload = {
                "company_id": company_id,
                "order_id": order.pk,
                "warehouse_id": payload["warehouse_id"],
                "items": [
                    {
                        "purchase_order_item_id": row["purchase_order_item_id"],
                        "quantity": format(row["quantity"], ".3f"),
                    }
                    for row in request_lines
                ],
            }
            request_hash = hashlib.sha256(
                json.dumps(hash_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
            ).hexdigest()

            previous = GoodsReceipt.objects.filter(
                company_id=company_id, idempotency_key=payload["idempotency_key"]
            ).prefetch_related("items").first()
            if previous:
                if previous.request_hash != request_hash or previous.order_id != order.pk:
                    raise ValidationError({
                        "idempotency_key": "This key was already used for a different receipt request."
                    })
                previous.refresh_from_db()
                previous_status = status.HTTP_200_OK if previous.status == GoodsReceipt.Status.COMPLETED else status.HTTP_202_ACCEPTED
                return Response(self._receipt_data(previous), status=previous_status)

            if order.status not in {
                PurchaseOrder.Status.APPROVED,
                PurchaseOrder.Status.PARTIALLY_RECEIVED,
            }:
                raise ValidationError({
                    "status": "Only approved or partially received orders can receive goods."
                })

            order_items = {
                line.pk: line
                for line in PurchaseOrderItem.objects.select_for_update().filter(
                    order_id=order.pk,
                    id__in=[row["purchase_order_item_id"] for row in request_lines],
                )
            }
            if len(order_items) != len(request_lines):
                raise ValidationError({
                    "items": "Every receipt line must belong to this purchase order."
                })

            stock_quantities = {}
            receipt_lines = []
            for row in request_lines:
                line = order_items[row["purchase_order_item_id"]]
                outstanding = line.quantity - line.received_quantity
                quantity = row["quantity"]
                if quantity > outstanding:
                    raise ValidationError({
                        "items": f"Receipt quantity exceeds outstanding quantity for {line.product_name} ({outstanding} remaining)."
                    })
                stock_quantities[line.product_id] = (
                    stock_quantities.get(line.product_id, Decimal("0.000")) + quantity
                )
                receipt_lines.append((line, quantity))
            stock_items = [
                {"product_id": product_id, "quantity": quantity}
                for product_id, quantity in sorted(stock_quantities.items())
            ]

            # Persist the receipt and saga before making any remote Inventory call.
            # The saga worker uses the same idempotency key for safe retries.
            receipt = GoodsReceipt.objects.create(
                company_id=company_id,
                order=order,
                warehouse_id=payload["warehouse_id"],
                idempotency_key=payload["idempotency_key"],
                request_hash=request_hash,
                status=GoodsReceipt.Status.PENDING_INVENTORY,
                received_by=request.user.id,
            )
            GoodsReceiptItem.objects.bulk_create([
                GoodsReceiptItem(
                    receipt=receipt,
                    purchase_order_item_id=line.pk,
                    product_id=line.product_id,
                    product_name=line.product_name,
                    quantity=quantity,
                )
                for line, quantity in receipt_lines
            ])

            create_purchase_saga(
                saga_type="purchases.goods_receipt",
                aggregate_type="GoodsReceipt",
                aggregate_id=receipt.pk,
                company_id=company_id,
                idempotency_key=f"goods-receipt-{company_id}-{key_digest}",
                payload={
                    "receipt_id": receipt.pk,
                    "company_id": company_id,
                    "user_id": request.user.id,
                    "inventory_key": inventory_key,
                    "order_number": order.order_number,
                    "request_hash": request_hash,
                },
            )

        execute_purchase_saga(f"goods-receipt-{company_id}-{key_digest}")
        receipt = GoodsReceipt.objects.prefetch_related("items").get(pk=receipt.pk)
        response_status = status.HTTP_200_OK if receipt.status == GoodsReceipt.Status.COMPLETED else status.HTTP_202_ACCEPTED
        return Response(self._receipt_data(receipt), status=response_status)

    @staticmethod
    def _receipt_data(receipt):
        return {
            "id": receipt.pk,
            "order_id": receipt.order_id,
            "warehouse_id": receipt.warehouse_id,
            "status": receipt.status,
            "idempotency_key": receipt.idempotency_key,
            "received_by": receipt.received_by,
            "received_at": receipt.received_at,
            "items": [
                {
                    # Needed by supplier returns, which reference receipt lines.
                    "goods_receipt_item_id": item.pk,
                    "purchase_order_item_id": item.purchase_order_item_id,
                    "product_id": item.product_id,
                    "product_name": item.product_name,
                    "quantity": item.quantity,
                }
                for item in receipt.items.all()
            ],
        }

class SupplierReturnLineInputSerializer(serializers.Serializer):
    goods_receipt_item_id = serializers.IntegerField(min_value=1)
    quantity = serializers.DecimalField(max_digits=14, decimal_places=3, min_value=Decimal("0.001"))


class SupplierReturnInputSerializer(serializers.Serializer):
    return_number = serializers.CharField(max_length=50, allow_blank=False, trim_whitespace=True)
    warehouse_id = serializers.IntegerField(min_value=1)
    reason = serializers.CharField(max_length=500, allow_blank=False, trim_whitespace=True)
    idempotency_key = serializers.CharField(max_length=70, allow_blank=False, trim_whitespace=True)
    items = SupplierReturnLineInputSerializer(many=True, allow_empty=False)

    def validate_items(self, items):
        ids = [item["goods_receipt_item_id"] for item in items]
        if len(ids) != len(set(ids)):
            raise serializers.ValidationError("A goods receipt line may appear only once per return.")
        return items


class PurchaseOrderSupplierReturnAPIView(RolePermissionRequiredMixin, APIView):
    """List or create supplier return requests; stock changes only on approval."""
    permission_map = {"read": "VIEW_PURCHASES", "write": "RETURN_PURCHASES"}

    @extend_schema(summary="List supplier returns of a purchase order", responses={200: SupplierReturnResponseSerializer(many=True)})
    def get(self, request, pk):
        company_id = request.user.company_id
        if not PurchaseOrder.objects.filter(
            pk=pk, company_id=company_id
        ).exists():
            from rest_framework.exceptions import NotFound
            raise NotFound("Purchase order not found.")
        returns = SupplierReturn.objects.filter(
            order_id=pk, company_id=company_id
        ).prefetch_related("items").order_by("-created_at")
        return Response([
            self._return_data(supplier_return) for supplier_return in returns
        ], status=status.HTTP_200_OK)

    @extend_schema(
        summary="Request a supplier return",
        description="Idempotent on idempotency_key: a replay returns the existing return with 200.",
        request=SupplierReturnInputSerializer,
        responses={201: SupplierReturnResponseSerializer, 200: SupplierReturnResponseSerializer},
    )
    def post(self, request, pk):
        input_serializer = SupplierReturnInputSerializer(data=request.data)
        input_serializer.is_valid(raise_exception=True)
        payload = input_serializer.validated_data
        company_id = request.user.company_id
        with transaction.atomic():
            try:
                order = PurchaseOrder.objects.select_for_update().get(
                    pk=pk, company_id=company_id
                )
            except PurchaseOrder.DoesNotExist:
                from rest_framework.exceptions import NotFound
                raise NotFound("Purchase order not found.")

            rows = sorted(payload["items"], key=lambda row: row["goods_receipt_item_id"])
            hash_payload = {
                "company_id": company_id,
                "order_id": order.pk,
                "warehouse_id": payload["warehouse_id"],
                "return_number": payload["return_number"],
                "reason": payload["reason"],
                "items": [
                    {"goods_receipt_item_id": row["goods_receipt_item_id"], "quantity": format(row["quantity"], ".3f")}
                    for row in rows
                ],
            }
            request_hash = hashlib.sha256(
                json.dumps(hash_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
            ).hexdigest()

            previous = SupplierReturn.objects.filter(
                company_id=company_id, idempotency_key=payload["idempotency_key"]
            ).prefetch_related("items").first()
            if previous:
                if previous.request_hash != request_hash or previous.order_id != order.pk:
                    raise ValidationError({"idempotency_key": "This key was already used for a different return."})
                return Response(self._return_data(previous), status=status.HTTP_200_OK)

            receipt_items = {
                item.pk: item
                for item in GoodsReceiptItem.objects.select_for_update().filter(
                    pk__in=[row["goods_receipt_item_id"] for row in rows],
                    receipt__company_id=company_id,
                    receipt__order_id=order.pk,
                ).select_related("receipt")
            }
            if len(receipt_items) != len(rows):
                raise ValidationError({"items": "Every return line must belong to a goods receipt for this purchase order."})

            return_lines = []
            for row in rows:
                receipt_item = receipt_items[row["goods_receipt_item_id"]]
                if receipt_item.receipt.warehouse_id != payload["warehouse_id"]:
                    raise ValidationError({"warehouse_id": "Goods must be returned from the warehouse where they were received."})
                already_reserved = SupplierReturnItem.objects.filter(
                    goods_receipt_item_id=receipt_item.pk,
                    supplier_return__company_id=company_id,
                    supplier_return__status__in=[
                        SupplierReturn.Status.PENDING_APPROVAL,
                           SupplierReturn.Status.PENDING_INVENTORY,
                        SupplierReturn.Status.COMPLETED,
                    ],
                ).aggregate(total=Sum("quantity"))["total"] or Decimal("0.000")
                available_to_return = receipt_item.quantity - already_reserved
                if row["quantity"] > available_to_return:
                    raise ValidationError({
                        "items": f"Return quantity exceeds unreturned received quantity for {receipt_item.product_name} ({available_to_return} remaining)."
                    })
                return_lines.append((receipt_item, row["quantity"]))

            supplier_return = SupplierReturn.objects.create(
                company_id=company_id,
                order=order,
                warehouse_id=payload["warehouse_id"],
                return_number=payload["return_number"],
                reason=payload["reason"],
                idempotency_key=payload["idempotency_key"],
                request_hash=request_hash,
                status=SupplierReturn.Status.PENDING_APPROVAL,
                created_by=request.user.id,
            )
            SupplierReturnItem.objects.bulk_create([
                SupplierReturnItem(
                    supplier_return=supplier_return,
                    goods_receipt_item_id=item.pk,
                    product_id=item.product_id,
                    product_name=item.product_name,
                    quantity=quantity,
                )
                for item, quantity in return_lines
            ])

            enqueue_event(aggregate_type="SupplierReturn",aggregate_id=supplier_return.pk,event_type="purchases.supplier_return.requested",payload={"company_id":company_id,"order_id":order.pk,"return_id":supplier_return.pk,"status":supplier_return.status})

        supplier_return = SupplierReturn.objects.prefetch_related("items").get(pk=supplier_return.pk)
        return Response(self._return_data(supplier_return), status=status.HTTP_201_CREATED)

    @staticmethod
    def _return_data(supplier_return):
        return {
            "id": supplier_return.pk,
            "order_id": supplier_return.order_id,
            "return_number": supplier_return.return_number,
            "warehouse_id": supplier_return.warehouse_id,
            "reason": supplier_return.reason,
            "status": supplier_return.status,
            "idempotency_key": supplier_return.idempotency_key,
            "created_by": supplier_return.created_by,
            "approved_by": supplier_return.approved_by,
            "approved_at": supplier_return.approved_at,
            "created_at": supplier_return.created_at,
            "items": [
                {
                    "goods_receipt_item_id": item.goods_receipt_item_id,
                    "product_id": item.product_id,
                    "product_name": item.product_name,
                    "quantity": item.quantity,
                }
                for item in supplier_return.items.all()
            ],
        }


class SupplierReturnApproveAPIView(RolePermissionRequiredMixin, APIView):
    permission_map = {"write": "APPROVE_PURCHASE_RETURNS"}

    @extend_schema(
        summary="Approve a supplier return",
        description="200 when inventory is updated, 202 while the stock-out is still pending.",
        request=None,
        responses={200: SupplierReturnResponseSerializer, 202: SupplierReturnResponseSerializer},
    )
    def post(self, request, pk, return_id):
        with transaction.atomic():
            try:
                supplier_return = SupplierReturn.objects.select_for_update().get(
                    pk=return_id, order_id=pk, company_id=request.user.company_id
                )
            except SupplierReturn.DoesNotExist:
                from rest_framework.exceptions import NotFound
                raise NotFound("Supplier return not found.")

            if supplier_return.status == SupplierReturn.Status.COMPLETED:
                return Response(PurchaseOrderSupplierReturnAPIView._return_data(
                    SupplierReturn.objects.prefetch_related("items").get(pk=supplier_return.pk)
                ), status=status.HTTP_200_OK)
            if supplier_return.status == SupplierReturn.Status.PENDING_INVENTORY:
                key_digest = hashlib.sha256(supplier_return.idempotency_key.encode("utf-8")).hexdigest()
                saga_key = f"supplier-return-{supplier_return.company_id}-{key_digest}"
            elif supplier_return.status == SupplierReturn.Status.PENDING_APPROVAL:
                key_digest = hashlib.sha256(supplier_return.idempotency_key.encode("utf-8")).hexdigest()
                saga_key = f"supplier-return-{supplier_return.company_id}-{key_digest}"
            else:
                raise ValidationError({"status": "Only pending supplier returns can be approved."})

            if supplier_return.status == SupplierReturn.Status.PENDING_APPROVAL:
                supplier_return.status = SupplierReturn.Status.PENDING_INVENTORY
                supplier_return.approved_by = request.user.id
                supplier_return.approved_at = timezone.now()
                supplier_return.save(update_fields=["status", "approved_by", "approved_at"])
                create_purchase_saga(
                    saga_type="purchases.supplier_return",
                    aggregate_type="SupplierReturn",
                    aggregate_id=supplier_return.pk,
                    company_id=supplier_return.company_id,
                    idempotency_key=saga_key,
                    payload={
                        "return_id": supplier_return.pk,
                        "company_id": supplier_return.company_id,
                        "user_id": request.user.id,
                        "inventory_key": f"supplier-return-{supplier_return.company_id}-{key_digest[:40]}",
                        "return_number": supplier_return.return_number,
                        "reason": supplier_return.reason,
                        "request_hash": supplier_return.request_hash,
                    },
                )

        execute_purchase_saga(saga_key)
        supplier_return = SupplierReturn.objects.prefetch_related("items").get(pk=supplier_return.pk)
        response_status = status.HTTP_200_OK if supplier_return.status == SupplierReturn.Status.COMPLETED else status.HTTP_202_ACCEPTED
        return Response(PurchaseOrderSupplierReturnAPIView._return_data(supplier_return), status=response_status)


class SupplierReturnCancelAPIView(RolePermissionRequiredMixin, APIView):
    """Cancel a pending supplier return and release its reserved quantities."""
    permission_map = {"write": "RETURN_PURCHASES"}

    @extend_schema(summary="Cancel a pending supplier return", request=None, responses={200: SupplierReturnResponseSerializer})
    def post(self, request, pk, return_id):
        with transaction.atomic():
            try:
                supplier_return = SupplierReturn.objects.select_for_update().get(
                    pk=return_id,
                    order_id=pk,
                    company_id=request.user.company_id,
                )
            except SupplierReturn.DoesNotExist:
                from rest_framework.exceptions import NotFound
                raise NotFound("Supplier return not found.")

            if supplier_return.status == SupplierReturn.Status.CANCELLED:
                return Response(
                    PurchaseOrderSupplierReturnAPIView._return_data(supplier_return),
                    status=status.HTTP_200_OK,
                )
            if supplier_return.status != SupplierReturn.Status.PENDING_APPROVAL:
                raise ValidationError({
                    "status": "Only pending supplier returns can be cancelled."
                })

            supplier_return.status = SupplierReturn.Status.CANCELLED
            supplier_return.save( update_fields=["status"])

        supplier_return = SupplierReturn.objects.prefetch_related("items").get(
            pk=supplier_return.pk
        )
        return Response(
            PurchaseOrderSupplierReturnAPIView._return_data(supplier_return),
            status=status.HTTP_200_OK,
        )


MATCHABLE_ORDER_STATUSES = (
    PurchaseOrder.Status.APPROVED,
    PurchaseOrder.Status.PARTIALLY_RECEIVED,
    PurchaseOrder.Status.RECEIVED,
)


class SupplierInvoiceDraftCreateAPIView(APIView):
    """Create a company-scoped draft from human-reviewed document fields only.

    Optional ``order_reference`` (e.g. "BC-2026-0021") links the supplier's approved
    order, and optional ``lines`` (SKU, quantity, unit price) become invoice lines
    matched to that order by SKU, ready for the three-way match. Nothing is posted.
    """
    permission_classes = [HasRequiredPermission]
    required_permission = "MANAGE_PURCHASES"

    def get_permissions(self):
        self.required_permission = (
            "VIEW_PURCHASES" if self.request.method in ("GET", "HEAD", "OPTIONS")
            else "MANAGE_PURCHASES"
        )
        return super().get_permissions()

    @extend_schema(summary="List supplier invoice drafts", responses={200: SupplierInvoiceDraftSerializer(many=True)})
    def get(self, request):
        drafts = SupplierInvoiceDraft.objects.filter(
            company_id=request.user.company_id
        ).order_by("-created_at")
        return Response(SupplierInvoiceDraftSerializer(drafts, many=True).data)

    @extend_schema(
        summary="Create a supplier invoice draft",
        request=SupplierInvoiceDraftCreateRequestSerializer,
        responses={201: SupplierInvoiceDraftCreateResponseSerializer, 409: DetailResponseSerializer},
    )
    def post(self, request):
        payload = {key: request.data[key] for key in request.data}
        order_reference = str(payload.pop("order_reference", "") or "").strip()
        lines_input = ReviewedInvoiceLineSerializer(data=payload.pop("lines", None) or [], many=True)
        lines_input.is_valid(raise_exception=True)
        serializer = SupplierInvoiceDraftSerializer(
            data=payload,
            context={
                "company_id": request.user.company_id,
                "token": (request.auth or {}).get("token") if isinstance(request.auth, dict) else None,
            },
        )
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        data["company_id"] = request.user.company_id
        data["created_by"] = request.user.id
        if data.get("purchase_order") is None and order_reference:
            data["purchase_order"] = PurchaseOrder.objects.filter(
                company_id=request.user.company_id,
                supplier_id=data["supplier_id"],
                order_number__iexact=order_reference,
                status__in=MATCHABLE_ORDER_STATUSES,
            ).first()
        try:
            with transaction.atomic():
                draft = SupplierInvoiceDraft.objects.create(**data)
                matched = self._create_lines(draft, lines_input.validated_data)
        except IntegrityError:
            return Response(
                {"detail": "A draft for this supplier invoice number already exists."},
                status=status.HTTP_409_CONFLICT,
            )
        body = SupplierInvoiceDraftSerializer(draft).data
        body["lines_created"] = len(lines_input.validated_data)
        body["lines_matched_to_order"] = matched
        return Response(body, status=status.HTTP_201_CREATED)

    @staticmethod
    def _create_lines(draft, lines):
        """Invoice lines; SKU → order line when the draft is linked. Returns how many lines were matched."""
        items_by_sku = {}
        if draft.purchase_order_id:
            for item in draft.purchase_order.items.all():
                items_by_sku.setdefault((item.sku or "").upper(), []).append(item)
        matched = 0
        for number, line in enumerate(lines, start=1):
            candidates = items_by_sku.get((line.get("sku") or "").upper(), [])
            item = candidates[0] if len(candidates) == 1 else None
            matched += item is not None
            rate = line.get("tax_rate")
            if rate is None:
                rate = item.tax_rate if item is not None else Decimal("0.00")
            base = (line["quantity"] * line["unit_price"]).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            tax = (base * rate / Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            description = line.get("description") or line.get("sku") or (item.product_name if item else "")
            SupplierInvoiceDraftLine.objects.create(
                draft=draft,
                line_number=number,
                description=(description or f"Line {number}")[:500],
                product_id=item.product_id if item is not None else None,
                purchase_order_item_id=item.pk if item is not None else None,
                quantity=line["quantity"],
                unit_price=line["unit_price"],
                tax_rate=rate,
                tax_amount=tax,
                line_total=base + tax,
            )
        return matched



class SupplierInvoiceDraftLinesAPIView(RolePermissionRequiredMixin, APIView):
    permission_map = {"read": "VIEW_PURCHASES", "write": "MANAGE_PURCHASES"}

    def _draft(self, request, draft_id):
        from rest_framework.exceptions import NotFound
        draft = SupplierInvoiceDraft.objects.filter(
            pk=draft_id, company_id=request.user.company_id
        ).first()
        if draft is None:
            raise NotFound("Supplier invoice draft not found.")
        return draft

    @extend_schema(summary="List supplier invoice draft lines", responses={200: SupplierInvoiceDraftLineSerializer(many=True)})
    def get(self, request, draft_id):
        draft = self._draft(request, draft_id)
        return Response(SupplierInvoiceDraftLineSerializer(draft.lines.all(), many=True).data)

    @extend_schema(summary="Add a line to a supplier invoice draft", request=SupplierInvoiceDraftLineSerializer, responses={201: SupplierInvoiceDraftLineSerializer})
    def post(self, request, draft_id):
        draft = self._draft(request, draft_id)
        if draft.status != SupplierInvoiceDraft.Status.DRAFT:
            raise ValidationError({"status": "Only draft invoices can be edited."})
        serializer = SupplierInvoiceDraftLineSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = dict(serializer.validated_data)
        if values.get("product_id") is not None:
            from .integrations import catalog_product
            try:
                catalog_product(values["product_id"], draft.company_id)
            except Exception:
                raise ValidationError({"product_id": "Product is unavailable for this company."})
        if values.get("purchase_order_item_id") is not None:
            if draft.purchase_order_id is None:
                raise ValidationError({"purchase_order_item_id": "Link a purchase order before matching a line."})
            po_line = PurchaseOrderItem.objects.filter(
                pk=values["purchase_order_item_id"], order_id=draft.purchase_order_id
            ).first()
            if po_line is None:
                raise ValidationError({"purchase_order_item_id": "Purchase order line does not belong to the linked order."})
            if values.get("product_id") is not None and values["product_id"] != po_line.product_id:
                raise ValidationError({"product_id": "Invoice product does not match the selected purchase order line."})
            values["product_id"] = po_line.product_id
        line = SupplierInvoiceDraftLine.objects.create(draft=draft, **values)
        return Response(SupplierInvoiceDraftLineSerializer(line).data, status=status.HTTP_201_CREATED)


class SupplierInvoiceDraftMatchAPIView(RolePermissionRequiredMixin, APIView):
    permission_map = {"read": "VIEW_PURCHASES"}

    @extend_schema(summary="Three-way match a supplier invoice draft", responses={200: InvoiceMatchResponseSerializer})
    def get(self, request, draft_id):
        from rest_framework.exceptions import NotFound
        draft = SupplierInvoiceDraft.objects.filter(
            pk=draft_id, company_id=request.user.company_id
        ).select_related("purchase_order").prefetch_related("lines").first()
        if draft is None:
            raise NotFound("Supplier invoice draft not found.")
        if draft.purchase_order is None:
            raise ValidationError({"purchase_order": "No purchase order is linked to this invoice."})

        order = draft.purchase_order
        if order.company_id != request.user.company_id or order.supplier_id != draft.supplier_id:
            raise ValidationError({"purchase_order": "Purchase order ownership or supplier mismatch."})

        results = []
        blocking = False
        invoice_lines = list(draft.lines.all())
        # Resolve every invoice line to exactly one PO line. Product-only
        # matching is allowed only when the product occurs once on the order.
        resolved = []
        for invoice_line in invoice_lines:
            if invoice_line.purchase_order_item_id:
                po_line = order.items.filter(pk=invoice_line.purchase_order_item_id).first()
            elif invoice_line.product_id:
                candidates = list(order.items.filter(product_id=invoice_line.product_id)[:2])
                po_line = candidates[0] if len(candidates) == 1 else None
            else:
                po_line = None
            if po_line is None or (
                invoice_line.product_id is not None and invoice_line.product_id != po_line.product_id
            ):
                results.append({
                    "invoice_line_id": invoice_line.pk,
                    "status": "UNMATCHED",
                    "reason": "No unique matching purchase order line; select the exact PO line.",
                })
                blocking = True
                continue
            resolved.append((invoice_line, po_line))

        # Compare cumulative invoiced quantity per PO line, not each invoice
        # line in isolation, to prevent split lines from bypassing receipt limits.
        invoiced_by_po_line = {}
        for invoice_line, po_line in resolved:
            invoiced_by_po_line[po_line.pk] = (
                invoiced_by_po_line.get(po_line.pk, Decimal("0.000")) + invoice_line.quantity
            )

        received_by_po_line = {}
        for invoice_line, po_line in resolved:
            if po_line.pk not in received_by_po_line:
                received_by_po_line[po_line.pk] = GoodsReceiptItem.objects.filter(
                    purchase_order_item_id=po_line.pk,
                    receipt__order=order,
                    receipt__company_id=request.user.company_id,
                    receipt__status=GoodsReceipt.Status.COMPLETED,
                ).aggregate(total=Sum("quantity"))["total"] or Decimal("0.000")
            received = received_by_po_line[po_line.pk]
            quantity_ok = invoiced_by_po_line[po_line.pk] <= received
            price_ok = abs(invoice_line.unit_price - po_line.unit_cost) <= Decimal("0.01")
            tax_ok = invoice_line.tax_rate == po_line.tax_rate
            line_status = "MATCHED" if quantity_ok and price_ok and tax_ok else "VARIANCE"
            if line_status != "MATCHED":
                blocking = True
            results.append({
                "invoice_line_id": invoice_line.pk,
                "purchase_order_item_id": po_line.pk,
                "ordered_quantity": str(po_line.quantity),
                "received_quantity": str(received),
                "invoiced_quantity": str(invoice_line.quantity),
                "total_invoiced_quantity_for_po_line": str(invoiced_by_po_line[po_line.pk]),
                "ordered_unit_price": str(po_line.unit_cost),
                "invoiced_unit_price": str(invoice_line.unit_price),
                "ordered_tax_rate": str(po_line.tax_rate),
                "invoiced_tax_rate": str(invoice_line.tax_rate),
                "quantity_match": quantity_ok,
                "price_match": price_ok,
                "tax_match": tax_ok,
                "status": line_status,
            })

        invoice_lines_total = sum((line.line_total for line in invoice_lines), Decimal("0.00"))
        header_total_match = invoice_lines_total == draft.total
        if not header_total_match:
            blocking = True
        return Response({
            "draft_id": draft.pk,
            "purchase_order_id": order.pk,
            "status": "VARIANCE" if blocking else "MATCHED",
            "header_total": str(draft.total),
            "lines_total": str(invoice_lines_total),
            "header_total_match": header_total_match,
            "lines": results,
            "approval_allowed": bool(results) and not blocking,
            "side_effects": "none",
        })


class SupplierInvoiceDraftApproveAPIView(RolePermissionRequiredMixin, APIView):
    permission_map = {"write": "MANAGE_PURCHASES"}

    @extend_schema(
        summary="Mark a matched supplier invoice draft as reviewed",
        request=None,
        responses={200: SupplierInvoiceDraftApproveResponseSerializer, 409: SupplierInvoiceDraftApproveConflictResponseSerializer},
    )
    def post(self, request, draft_id):
        from rest_framework.exceptions import NotFound
        with transaction.atomic():
            draft = SupplierInvoiceDraft.objects.select_for_update().filter(
                pk=draft_id, company_id=request.user.company_id
            ).first()
            if draft is None:
                raise NotFound("Supplier invoice draft not found.")
            if draft.status == SupplierInvoiceDraft.Status.REVIEWED:
                return Response({"id": draft.pk, "status": draft.status, "side_effects": "none"})
            if draft.status != SupplierInvoiceDraft.Status.DRAFT or draft.purchase_order_id is None:
                raise ValidationError({"status": "Only a draft linked to a purchase order can be reviewed."})
            if not draft.lines.exists():
                raise ValidationError({"lines": "At least one invoice line is required."})
            # Reuse the read-only match calculation; approval does not post inventory or accounting.
            match_request = request
            match_response = SupplierInvoiceDraftMatchAPIView().get(match_request, draft.pk)
            if match_response.data.get("approval_allowed") is not True:
                return Response({"detail": "Invoice has unresolved matching variances.", "matching": match_response.data}, status=status.HTTP_409_CONFLICT)
            draft.status = SupplierInvoiceDraft.Status.REVIEWED
            draft.save(update_fields=["status", "updated_at"])
        return Response({"id": draft.pk, "status": draft.status, "side_effects": "none"})


class SupplierInvoiceDraftLinkOrderAPIView(RolePermissionRequiredMixin, APIView):
    permission_map = {"write": "MANAGE_PURCHASES"}

    @extend_schema(
        summary="Link a supplier invoice draft to a purchase order",
        request=SupplierInvoiceDraftLinkOrderRequestSerializer,
        responses={200: SupplierInvoiceDraftSerializer},
    )
    def post(self, request, draft_id):
        from rest_framework.exceptions import NotFound
        with transaction.atomic():
            draft = SupplierInvoiceDraft.objects.select_for_update().filter(
                pk=draft_id, company_id=request.user.company_id
            ).first()
            if draft is None:
                raise NotFound("Supplier invoice draft not found.")
            if draft.status != SupplierInvoiceDraft.Status.DRAFT:
                raise ValidationError({"status": "Only draft invoices can be linked to a purchase order."})
            order_id = request.data.get("purchase_order_id")
            if not order_id:
                raise ValidationError({"purchase_order_id": "A purchase order is required."})
            order = PurchaseOrder.objects.filter(
                pk=order_id, company_id=request.user.company_id,
                supplier_id=draft.supplier_id,
                status__in=[
                    PurchaseOrder.Status.APPROVED,
                    PurchaseOrder.Status.PARTIALLY_RECEIVED,
                    PurchaseOrder.Status.RECEIVED,
                ],
            ).first()
            if order is None:
                raise ValidationError({"purchase_order_id": "Purchase order must belong to this company and supplier and be approved."})
            if draft.purchase_order_id and draft.purchase_order_id != order.pk:
                raise ValidationError({"purchase_order_id": "This invoice is already linked to another purchase order."})
            draft.purchase_order = order
            draft.save(update_fields=["purchase_order", "updated_at"])
        return Response(SupplierInvoiceDraftSerializer(draft).data)


# --- Alerts (contract: docs/ALERTS_API.md) ----------------------------------------------
from rest_framework.permissions import AllowAny  # noqa: E402

from stockflow_common.alerts import (  # noqa: E402
    AlertsResponseSerializer, alert, alerts_response, company_id_param, require_service_token, saga_alerts,
)
from stockflow_common.permissions import HasRequiredPermission  # noqa: E402

DRAFT_REVIEW_MEDIUM_AFTER_DAYS = 7


def supplier_invoice_review_alerts(company_id, today=None):
    today = today or timezone.localdate()
    drafts = SupplierInvoiceDraft.objects.filter(
        company_id=company_id, status=SupplierInvoiceDraft.Status.DRAFT,
    ).order_by("created_at")[:500]
    found = []
    for draft in drafts:
        age = (today - timezone.localtime(draft.created_at).date()).days
        found.append(alert(
            f"supplier-invoice-{draft.pk}",
            "SUPPLIER_INVOICE_TO_REVIEW",
            "MEDIUM" if age > DRAFT_REVIEW_MEDIUM_AFTER_DAYS else "LOW",
            draft.created_at,
            "/purchases",
            {
                "draft_id": draft.pk,
                "invoice_number": draft.invoice_number,
                "supplier_id": draft.supplier_id,
                "total": f"{draft.total:.2f}",
                "currency": draft.currency,
                "purchase_order_id": draft.purchase_order_id,
                "age_days": age,
            },
        ))
    return found


def purchases_alerts(company_id, include_sagas=True):
    found = supplier_invoice_review_alerts(company_id)
    if include_sagas:
        found += saga_alerts(company_id, "/purchases")
    return found


class PurchasesAlertsAPIView(APIView):
    """Supplier invoices waiting for review for VIEW_PURCHASES; sagas only for MANAGE_PURCHASES."""
    permission_classes = [HasRequiredPermission]
    required_permission = "VIEW_PURCHASES"

    @extend_schema(summary="Purchasing alerts for the signed-in company", responses=AlertsResponseSerializer)
    def get(self, request):
        include_sagas = "MANAGE_PURCHASES" in request.user.permissions
        return alerts_response("purchases", purchases_alerts(request.user.company_id, include_sagas))


class InternalPurchasesAlertsAPIView(APIView):
    """Same alerts, sagas included, for the e-mail digest (service token, company in the query)."""
    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(exclude=True)
    def get(self, request):
        require_service_token(request)
        return alerts_response("purchases", purchases_alerts(company_id_param(request)))
