
from rest_framework import generics, filters
from rest_framework.exceptions import ValidationError

from .models import SalesOrder
from .serializers import SalesOrderSerializer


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

        if serializer.instance.status != SalesOrder.Status.DRAFT:
            raise ValidationError(
                "Only draft orders can be modified."
            )

        serializer.save()

    def perform_destroy(self, instance):

        if instance.status != SalesOrder.Status.DRAFT:
            raise ValidationError(
                "Only draft orders can be deleted."
            )

        instance.delete(using='sales')
