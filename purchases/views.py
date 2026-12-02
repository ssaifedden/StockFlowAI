from django.db import transaction
from django.utils import timezone
from rest_framework import generics, status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import RolePermissionRequiredMixin
from .models import PurchaseOrder
from .serializers import PurchaseOrderSerializer


class PurchaseOrderListCreateAPIView(RolePermissionRequiredMixin, generics.ListCreateAPIView):
    serializer_class = PurchaseOrderSerializer
    permission_map = {"read": "VIEW_PURCHASES", "write": "MANAGE_PURCHASES"}

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["company_id"] = self.request.user.company_id
        return context

    def perform_create(self, serializer):
        # Tenant ownership must come from the authenticated user, never the request body.
        serializer.save(
            company_id=self.request.user.company_id,
            created_by=self.request.user.id,
        )

    def get_queryset(self):
        queryset = PurchaseOrder.objects.using("purchases").filter(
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


class PurchaseOrderDetailAPIView(RolePermissionRequiredMixin, generics.RetrieveUpdateDestroyAPIView):
    serializer_class = PurchaseOrderSerializer
    permission_map = {"read": "VIEW_PURCHASES", "write": "MANAGE_PURCHASES"}

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["company_id"] = self.request.user.company_id
        return context

    def get_queryset(self):
        return PurchaseOrder.objects.using("purchases").filter(
            company_id=self.request.user.company_id
        ).prefetch_related("items")

    def perform_destroy(self, instance):
        with transaction.atomic(using="purchases"):
            order = PurchaseOrder.objects.using("purchases").select_for_update().get(
                pk=instance.pk, company_id=self.request.user.company_id
            )
            if order.status != PurchaseOrder.Status.DRAFT:
                raise ValidationError("Only draft purchase orders can be deleted.")
            order.delete(using="purchases")


class PurchaseOrderSubmitAPIView(RolePermissionRequiredMixin, APIView):
    permission_map = {"write": "MANAGE_PURCHASES"}

    def post(self, request, pk):
        with transaction.atomic(using="purchases"):
            try:
                order = PurchaseOrder.objects.using("purchases").select_for_update().get(
                    pk=pk, company_id=request.user.company_id
                )
            except PurchaseOrder.DoesNotExist:
                from rest_framework.exceptions import NotFound
                raise NotFound("Purchase order not found.")
            if order.status != PurchaseOrder.Status.DRAFT:
                raise ValidationError({"status": "Only draft orders can be submitted."})
            if not order.items.using("purchases").exists():
                raise ValidationError({"items": "Cannot submit an empty purchase order."})
            order.status = PurchaseOrder.Status.SUBMITTED
            order.save(using="purchases", update_fields=["status", "updated_at"])
        return Response(PurchaseOrderSerializer(order).data, status=status.HTTP_200_OK)


class PurchaseOrderApproveAPIView(RolePermissionRequiredMixin, APIView):
    permission_map = {"write": "APPROVE_PURCHASES"}

    def post(self, request, pk):
        with transaction.atomic(using="purchases"):
            try:
                order = PurchaseOrder.objects.using("purchases").select_for_update().get(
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
            order.save(using="purchases", update_fields=["status", "approved_by", "approved_at", "updated_at"])
        return Response(PurchaseOrderSerializer(order).data, status=status.HTTP_200_OK)



class PurchaseOrderCancelAPIView(RolePermissionRequiredMixin, APIView):
    permission_map = {"write": "MANAGE_PURCHASES"}

    def post(self, request, pk):
        with transaction.atomic(using="purchases"):
            try:
                order = PurchaseOrder.objects.using("purchases").select_for_update().get(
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
            order.save(using="purchases", update_fields=["status", "updated_at"])
        return Response(PurchaseOrderSerializer(order).data, status=status.HTTP_200_OK)
