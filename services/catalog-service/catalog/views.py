from django.db.models.deletion import ProtectedError
from rest_framework import generics, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from .models import Category, Product
from .permissions import HasCatalogPermission
from .serializers import CategorySerializer, ProductSerializer

class HealthView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    def get(self, request):
        return Response({"service": "catalog-service", "status": "ok"})

class CatalogPermissionMixin:
    def get_permissions(self):
        self.required_permission = "VIEW_PRODUCTS" if self.request.method in ("GET", "HEAD", "OPTIONS") else "MANAGE_PRODUCTS"
        return [HasCatalogPermission()]

class CategoryListCreateView(CatalogPermissionMixin, generics.ListCreateAPIView):
    serializer_class = CategorySerializer
    def get_queryset(self):
        return Category.objects.filter(company_id=self.request.user.company_id).order_by("name")
    def perform_create(self, serializer):
        serializer.save(company_id=self.request.user.company_id)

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

class ProductListCreateView(CatalogPermissionMixin, generics.ListCreateAPIView):
    serializer_class = ProductSerializer
    def get_queryset(self):
        return Product.objects.filter(company_id=self.request.user.company_id).select_related("category").order_by("name")
    def perform_create(self, serializer):
        serializer.save(company_id=self.request.user.company_id)

class ProductDetailView(CatalogPermissionMixin, generics.RetrieveUpdateDestroyAPIView):
    serializer_class = ProductSerializer
    def get_queryset(self):
        return Product.objects.filter(company_id=self.request.user.company_id).select_related("category")
    def perform_destroy(self, instance):
        # Product IDs remain stable for inventory/sales history; deletion is a soft deactivation.
        instance.is_active = False
        instance.save(update_fields=["is_active", "updated_at"])
