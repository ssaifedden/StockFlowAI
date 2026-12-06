from django.db.models.deletion import ProtectedError
from rest_framework import generics, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view, inline_serializer
from rest_framework import serializers
from .models import Category, Product
from stockflow_common.permissions import HasRequiredPermission
from .serializers import CategorySerializer, ProductSerializer

class HealthView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    def get(self, request):
        return Response({"service": "catalog-service", "status": "ok"})

class CatalogPermissionMixin:
    def get_permissions(self):
        self.required_permission = "VIEW_PRODUCTS" if self.request.method in ("GET", "HEAD", "OPTIONS") else "MANAGE_PRODUCTS"
        return [HasRequiredPermission()]

@extend_schema_view(
    get=extend_schema(summary="List categories"),
    post=extend_schema(summary="Create a category"),
)
class CategoryListCreateView(CatalogPermissionMixin, generics.ListCreateAPIView):
    serializer_class = CategorySerializer
    def get_queryset(self):
        return Category.objects.filter(company_id=self.request.user.company_id).order_by("name")
    def perform_create(self, serializer):
        serializer.save(company_id=self.request.user.company_id)

@extend_schema_view(
    get=extend_schema(summary="Get a category"),
    put=extend_schema(summary="Replace a category"),
    patch=extend_schema(summary="Update a category"),
    delete=extend_schema(
        summary="Delete a category",
        responses={
            204: OpenApiResponse(description="Category deleted."),
            409: OpenApiResponse(
                response=inline_serializer("CategoryDeleteConflictResponse", fields={"error": serializers.CharField()}),
                description="The category still contains products.",
            ),
        },
    ),
)
class CategoryDetailView(CatalogPermissionMixin, generics.RetrieveUpdateDestroyAPIView):
    serializer_class = CategorySerializer
    def get_queryset(self):
        return Category.objects.filter(company_id=self.request.user.company_id)
    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        try:
            self.perform_destroy(instance)
        except ProtectedError:
            return Response({"error": "Cannot delete this category because it contains products."}, status=status.HTTP_409_CONFLICT)
        return Response(status=status.HTTP_204_NO_CONTENT)

@extend_schema_view(
    get=extend_schema(summary="List products"),
    post=extend_schema(summary="Create a product"),
)
class ProductListCreateView(CatalogPermissionMixin, generics.ListCreateAPIView):
    serializer_class = ProductSerializer
    def get_queryset(self):
        return Product.objects.filter(company_id=self.request.user.company_id).select_related("category").order_by("name")
    def perform_create(self, serializer):
        serializer.save(company_id=self.request.user.company_id)

@extend_schema_view(
    get=extend_schema(summary="Get a product"),
    put=extend_schema(summary="Replace a product"),
    patch=extend_schema(summary="Update a product"),
    delete=extend_schema(summary="Deactivate a product (soft delete)"),
)
class ProductDetailView(CatalogPermissionMixin, generics.RetrieveUpdateDestroyAPIView):
    serializer_class = ProductSerializer
    def get_queryset(self):
        return Product.objects.filter(company_id=self.request.user.company_id).select_related("category")
    def perform_destroy(self, instance):
        # Product IDs remain stable for inventory/sales history; deletion is a soft deactivation.
        instance.is_active = False
        instance.save(update_fields=["is_active", "updated_at"])

class InternalProductValidationView(APIView):
    """Private service-to-service product ownership check; never exposed through the public gateway."""
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request, product_id):
        from django.conf import settings
        from django.http import HttpResponse
        from rest_framework.exceptions import PermissionDenied
        supplied = request.headers.get("X-Service-Token", "")
        expected = settings.AUTH_SERVICE_SHARED_SECRET
        if not expected or not supplied or not __import__("hmac").compare_digest(supplied, expected):
            raise PermissionDenied("Invalid service credentials.")
        try:
            company_id = int(request.data.get("company_id"))
        except (TypeError, ValueError):
            return Response({"valid": False, "detail": "Invalid company identifier."}, status=400)
        product = Product.objects.filter(id=product_id, company_id=company_id).first()
        if product is None:
            return Response({"valid": False}, status=404)
        require_active = request.data.get("require_active", True)
        if isinstance(require_active, str):
            require_active = require_active.lower() not in ("false", "0", "no")
        if require_active and not product.is_active:
            return Response({"valid": False}, status=409)
        return Response({"valid": True, "product_id": product.id, "company_id": product.company_id, "is_active": product.is_active})

class InternalProductSnapshotView(APIView):
    authentication_classes=[]
    permission_classes=[AllowAny]
    def get(self,request,product_id):
        import hmac
        from django.conf import settings
        from rest_framework.exceptions import PermissionDenied
        supplied=request.headers.get("X-Service-Token","")
        expected=settings.AUTH_SERVICE_SHARED_SECRET
        if not expected or not supplied or not hmac.compare_digest(supplied,expected):
            raise PermissionDenied("Invalid service credentials.")
        product=Product.objects.filter(pk=product_id).first()
        if product is None: return Response({"detail":"Product not found."},status=404)
        return Response({"id":product.pk,"company_id":product.company_id,"name":product.name,"sku":product.sku,"selling_price":product.selling_price,"purchase_price":product.purchase_price,"tax_rate":product.tax_rate,"is_active":product.is_active})
