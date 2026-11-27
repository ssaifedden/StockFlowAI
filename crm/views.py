from rest_framework import generics, filters

from .models import Customer, Supplier
from .serializers import CustomerSerializer, SupplierSerializer
from .pagination import CRMPagination


class CustomerListCreateAPIView(generics.ListCreateAPIView):
    serializer_class = CustomerSerializer


    filter_backends = [filters.SearchFilter]
    search_fields = ['name', 'email', 'phone']
    pagination_class = CRMPagination

    def get_queryset(self):
        return Customer.objects.filter(
            company_id=self.request.user.company_id,
            is_active=True
        )

    def perform_create(self, serializer):
        serializer.save(
            company_id=self.request.user.company_id
        )


class SupplierListCreateAPIView(generics.ListCreateAPIView):
    serializer_class = SupplierSerializer


    filter_backends = [filters.SearchFilter]
    search_fields = ['name', 'email', 'phone']
    pagination_class = CRMPagination

    def get_queryset(self):
        return Supplier.objects.filter(
            company_id=self.request.user.company_id,
            is_active=True
        )

    def perform_create(self, serializer):
        serializer.save(
            company_id=self.request.user.company_id
        )


class CustomerDetailAPIView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = CustomerSerializer

    def get_queryset(self):
        return Customer.objects.filter(
            company_id=self.request.user.company_id,
            is_active=True
        )

    def perform_destroy(self, instance):
        instance.is_active = False
        instance.save()


class SupplierDetailAPIView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = SupplierSerializer

    def get_queryset(self):
        return Supplier.objects.filter(
            company_id=self.request.user.company_id,
            is_active=True
        )

    def perform_destroy(self, instance):
        instance.is_active = False
        instance.save()