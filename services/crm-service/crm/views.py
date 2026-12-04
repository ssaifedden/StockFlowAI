from rest_framework import generics, filters
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from .models import Customer, Supplier
from .permissions import HasCRMAccess
from .serializers import CustomerSerializer, SupplierSerializer
class HealthView(APIView):
    authentication_classes=[]
    permission_classes=[AllowAny]
    def get(self,request): return Response({"service":"crm-service","status":"ok"})
class CRMAccessMixin:
    def get_permissions(self):
        read=self.request.method in ("GET","HEAD","OPTIONS")
        self.required_permission=("VIEW_CUSTOMERS" if read else "MANAGE_CUSTOMERS") if self.resource=="customer" else ("VIEW_SUPPLIERS" if read else "MANAGE_SUPPLIERS")
        return [HasCRMAccess()]
class CustomerListCreateAPIView(CRMAccessMixin,generics.ListCreateAPIView):
    resource="customer"
    serializer_class=CustomerSerializer
    filter_backends=[filters.SearchFilter]
    search_fields=["name","email","phone"]
    def get_queryset(self): return Customer.objects.filter(company_id=self.request.user.company_id,is_active=True)
    def perform_create(self,serializer): serializer.save(company_id=self.request.user.company_id)
class SupplierListCreateAPIView(CRMAccessMixin,generics.ListCreateAPIView):
    resource="supplier"
    serializer_class=SupplierSerializer
    filter_backends=[filters.SearchFilter]
    search_fields=["name","email","phone"]
    def get_queryset(self): return Supplier.objects.filter(company_id=self.request.user.company_id,is_active=True)
    def perform_create(self,serializer): serializer.save(company_id=self.request.user.company_id)
class CustomerDetailAPIView(CRMAccessMixin,generics.RetrieveUpdateDestroyAPIView):
    resource="customer"
    serializer_class=CustomerSerializer
    def get_queryset(self): return Customer.objects.filter(company_id=self.request.user.company_id,is_active=True)
    def perform_destroy(self,instance): instance.is_active=False; instance.save(update_fields=["is_active","updated_at"])
class SupplierDetailAPIView(CRMAccessMixin,generics.RetrieveUpdateDestroyAPIView):
    resource="supplier"
    serializer_class=SupplierSerializer
    def get_queryset(self): return Supplier.objects.filter(company_id=self.request.user.company_id,is_active=True)
    def perform_destroy(self,instance): instance.is_active=False; instance.save(update_fields=["is_active","updated_at"])
