from django.db.models.deletion import ProtectedError

from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import Category, Product
from .serializers import CategorySerializer, ProductSerializer
from accounts.permissions import HasRolePermission


class CategoryListCreateView(generics.ListCreateAPIView):

    serializer_class = CategorySerializer

    def get_permissions(self):
        self.required_permission = (
            'VIEW_PRODUCTS'
            if self.request.method in ('GET', 'HEAD', 'OPTIONS')
            else 'MANAGE_PRODUCTS'
        )

        return [
            IsAuthenticated(),
            HasRolePermission()
        ]

    def get_queryset(self):
        return Category.objects.filter(
            company_id=self.request.user.company_id
        ).order_by('name')

    def perform_create(self, serializer):
        serializer.save(
            company_id=self.request.user.company_id
        )


class CategoryDetailView(generics.RetrieveUpdateDestroyAPIView):

    serializer_class = CategorySerializer

    def get_permissions(self):
        self.required_permission = (
            'VIEW_PRODUCTS'
            if self.request.method in ('GET', 'HEAD', 'OPTIONS')
            else 'MANAGE_PRODUCTS'
        )

        return [
            IsAuthenticated(),
            HasRolePermission()
        ]

    def get_queryset(self):
        return Category.objects.filter(
            company_id=self.request.user.company_id
        )

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()

        try:
            self.perform_destroy(instance)

        except ProtectedError:
            return Response(
                {
                    "error": (
                        "Cannot delete this category because "
                        "it contains products."
                    )
                },
                status=status.HTTP_409_CONFLICT
            )

        return Response(
            status=status.HTTP_204_NO_CONTENT
        )


class ProductListCreateView(generics.ListCreateAPIView):

    serializer_class = ProductSerializer

    def get_permissions(self):
        self.required_permission = (
            'VIEW_PRODUCTS'
            if self.request.method in ('GET', 'HEAD', 'OPTIONS')
            else 'MANAGE_PRODUCTS'
        )

        return [
            IsAuthenticated(),
            HasRolePermission()
        ]

    def get_queryset(self):
        return Product.objects.filter(
            company_id=self.request.user.company_id
        ).select_related('category').order_by('name')

    def perform_create(self, serializer):
        serializer.save(
            company_id=self.request.user.company_id
        )


class ProductDetailView(generics.RetrieveUpdateDestroyAPIView):

    serializer_class = ProductSerializer

    def get_permissions(self):
        self.required_permission = (
            'VIEW_PRODUCTS'
            if self.request.method in ('GET', 'HEAD', 'OPTIONS')
            else 'MANAGE_PRODUCTS'
        )

        return [
            IsAuthenticated(),
            HasRolePermission()
        ]

    def get_queryset(self):
        return Product.objects.filter(
            company_id=self.request.user.company_id
        ).select_related('category')

    def perform_destroy(self, instance):
        # Inventory and Sales keep scalar product IDs across separate
        # databases, so preserve this row for historical references and
        # possible cancellation reversals.
        instance.is_active = False
        instance.save(using='catalog', update_fields=['is_active', 'updated_at'])