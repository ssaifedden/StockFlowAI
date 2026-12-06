from rest_framework import generics, filters
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from .models import Customer, Supplier
from stockflow_common.pagination import OptionalPageNumberPagination
from stockflow_common.permissions import HasRequiredPermission
from .serializers import CustomerSerializer, SupplierSerializer
class HealthView(APIView):
    authentication_classes=[]
    permission_classes=[AllowAny]
    def get(self,request): return Response({"service":"crm-service","status":"ok"})
class CRMAccessMixin:
    def get_permissions(self):
        read=self.request.method in ("GET","HEAD","OPTIONS")
        self.required_permission=("VIEW_CUSTOMERS" if read else "MANAGE_CUSTOMERS") if self.resource=="customer" else ("VIEW_SUPPLIERS" if read else "MANAGE_SUPPLIERS")
        return [HasRequiredPermission()]
class CustomerListCreateAPIView(CRMAccessMixin,generics.ListCreateAPIView):
    resource="customer"
    pagination_class=OptionalPageNumberPagination  # ?page / ?page_size -> paged; otherwise a plain list
    serializer_class=CustomerSerializer
    filter_backends=[filters.SearchFilter]
    search_fields=["name","email","phone"]
    def get_queryset(self): return Customer.objects.filter(company_id=self.request.user.company_id,is_active=True)
    def perform_create(self,serializer): serializer.save(company_id=self.request.user.company_id)
class SupplierListCreateAPIView(CRMAccessMixin,generics.ListCreateAPIView):
    resource="supplier"
    pagination_class=OptionalPageNumberPagination  # ?page / ?page_size -> paged; otherwise a plain list
    serializer_class=SupplierSerializer
    filter_backends=[filters.SearchFilter]
    search_fields=["name","email","phone","ice"]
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

class InternalCustomerSnapshotView(APIView):
    authentication_classes=[]
    permission_classes=[AllowAny]
    def get(self,request,customer_id):
        import hmac
        from django.conf import settings
        from rest_framework.exceptions import PermissionDenied
        supplied=request.headers.get("X-Service-Token","")
        expected=settings.AUTH_SERVICE_SHARED_SECRET
        if not expected or not supplied or not hmac.compare_digest(supplied,expected):
            raise PermissionDenied("Invalid service credentials.")
        customer=Customer.objects.filter(pk=customer_id).first()
        if customer is None: return Response({"detail":"Customer not found."},status=404)
        return Response({"id":customer.pk,"company_id":customer.company_id,"name":customer.name,"email":customer.email,"is_active":customer.is_active})

class InternalSupplierSnapshotView(APIView):
    authentication_classes=[]
    permission_classes=[AllowAny]
    def get(self,request,supplier_id):
        import hmac
        from django.conf import settings
        from rest_framework.exceptions import PermissionDenied
        supplied=request.headers.get("X-Service-Token","")
        expected=settings.AUTH_SERVICE_SHARED_SECRET
        if not expected or not supplied or not hmac.compare_digest(supplied,expected):
            raise PermissionDenied("Invalid service credentials.")
        supplier=Supplier.objects.filter(pk=supplier_id).first()
        if supplier is None: return Response({"detail":"Supplier not found."},status=404)
        return Response({"id":supplier.pk,"company_id":supplier.company_id,"name":supplier.name,"email":supplier.email,"is_active":supplier.is_active})
