from django.urls import path

from .views import (
    CustomerListCreateAPIView,
    SupplierListCreateAPIView,
    CustomerDetailAPIView,
    SupplierDetailAPIView,
)

urlpatterns = [
    # Customers
    path(
        'customers/',
        CustomerListCreateAPIView.as_view(),
        name='customer-list-create'
    ),
    path(
        'customers/<int:pk>/',
        CustomerDetailAPIView.as_view(),
        name='customer-detail'
    ),

    # Suppliers
    path(
        'suppliers/',
        SupplierListCreateAPIView.as_view(),
        name='supplier-list-create'
    ),
    path(
        'suppliers/<int:pk>/',
        SupplierDetailAPIView.as_view(),
        name='supplier-detail'
    ),
]