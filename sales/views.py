from django.db import transaction
from rest_framework import generics, filters, status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from .models import SalesOrder
from .serializers import SalesOrderSerializer
from .services import validate_order_transition


class SalesOrderListCreateAPIView(generics.ListCreateAPIView):

    serializer_class = SalesOrderSerializer

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["company_id"] = self.request.user.company_id
        return context

    filter_backends = [filters.SearchFilter]
    search_fields = ['order_number', 'status']

    def get_queryset(self):
        return SalesOrder.objects.using('sales').filter(
            company_id=self.request.user.company_id
        ).prefetch_related('items').order_by('-created_at')

    def perform_create(self, serializer):
        serializer.save(
            company_id=self.request.user.company_id,
            created_by=self.request.user.id
        )


class SalesOrderDetailAPIView(generics.RetrieveUpdateDestroyAPIView):

    serializer_class = SalesOrderSerializer

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["company_id"] = self.request.user.company_id
        return context

    def get_queryset(self):
        return SalesOrder.objects.using('sales').filter(
            company_id=self.request.user.company_id
        ).prefetch_related('items')

    def perform_update(self, serializer):
        serializer.save()

    def perform_destroy(self, instance):
        if instance.status != SalesOrder.Status.DRAFT:
            raise ValidationError(
                "Only draft orders can be deleted."
            )
        instance.delete(using='sales')


class SalesOrderStatusAPIView(generics.GenericAPIView):
    """Apply one explicit, validated lifecycle transition to an order."""

    serializer_class = SalesOrderSerializer
    target_status = None

    def get_queryset(self):
        return SalesOrder.objects.using('sales').filter(
            company_id=self.request.user.company_id
        )

    def post(self, request, *args, **kwargs):
        # Resolve through the tenant-scoped queryset first, then lock the
        # authoritative row inside the sales database transaction.
        order = self.get_object()

        with transaction.atomic(using='sales'):
            order = SalesOrder.objects.using('sales').select_for_update().get(
                pk=order.pk,
                company_id=request.user.company_id
            )

            try:
                validate_order_transition(order.status, self.target_status)
            except ValueError as exc:
                raise ValidationError({'status': str(exc)})

            order.status = self.target_status
            order.save(using='sales', update_fields=['status', 'updated_at'])

        serializer = self.get_serializer(order)
        return Response(serializer.data, status=status.HTTP_200_OK)


class SalesOrderConfirmAPIView(SalesOrderStatusAPIView):
    target_status = SalesOrder.Status.CONFIRMED


class SalesOrderCancelAPIView(SalesOrderStatusAPIView):
    target_status = SalesOrder.Status.CANCELLED
