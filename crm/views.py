from rest_framework import generics, filters

from accounts.permissions import RolePermissionRequiredMixin
from .models import Customer, Supplier
from .serializers import CustomerSerializer, SupplierSerializer
from .pagination import CRMPagination


class CustomerListCreateAPIView(RolePermissionRequiredMixin, generics.ListCreateAPIView):
    serializer_class = CustomerSerializer
    permission_map = {
        "read": "VIEW_CUSTOMERS",
        "write": "MANAGE_CUSTOMERS",
    }

    filter_backends = [filters.SearchFilter]
    search_fields = ["name", "email", "phone"]
    pagination_class = CRMPagination

    def get_queryset(self):
        return Customer.objects.using("crm").filter(
            company_id=self.request.user.company_id,
            is_active=True,
        )

    def perform_create(self, serializer):
        serializer.save(company_id=self.request.user.company_id)


class SupplierListCreateAPIView(RolePermissionRequiredMixin, generics.ListCreateAPIView):
    serializer_class = SupplierSerializer
    permission_map = {
        "read": "VIEW_SUPPLIERS",
        "write": "MANAGE_SUPPLIERS",
    }

    filter_backends = [filters.SearchFilter]
    search_fields = ["name", "email", "phone"]
    pagination_class = CRMPagination

    def get_queryset(self):
        return Supplier.objects.using("crm").filter(
            company_id=self.request.user.company_id,
            is_active=True,
        )

    def perform_create(self, serializer):
        serializer.save(company_id=self.request.user.company_id)


class CustomerDetailAPIView(RolePermissionRequiredMixin, generics.RetrieveUpdateDestroyAPIView):
    serializer_class = CustomerSerializer
    permission_map = {
        "read": "VIEW_CUSTOMERS",
        "write": "MANAGE_CUSTOMERS",
    }

    def get_queryset(self):
        return Customer.objects.using("crm").filter(
            company_id=self.request.user.company_id,
            is_active=True,
        )

    def perform_destroy(self, instance):
        instance.is_active = False
        instance.save(using="crm", update_fields=["is_active", "updated_at"])


class SupplierDetailAPIView(RolePermissionRequiredMixin, generics.RetrieveUpdateDestroyAPIView):
    serializer_class = SupplierSerializer
    permission_map = {
        "read": "VIEW_SUPPLIERS",
        "write": "MANAGE_SUPPLIERS",
    }

    def get_queryset(self):
        return Supplier.objects.using("crm").filter(
            company_id=self.request.user.company_id,
            is_active=True,
        )

    def perform_destroy(self, instance):
        instance.is_active = False
        instance.save(using="crm", update_fields=["is_active", "updated_at"])
