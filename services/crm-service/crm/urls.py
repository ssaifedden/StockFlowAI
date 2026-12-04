from django.urls import path
from .views import CustomerListCreateAPIView,CustomerDetailAPIView,SupplierListCreateAPIView,SupplierDetailAPIView,InternalCustomerSnapshotView
urlpatterns=[
 path('internal/customer/<int:customer_id>/',InternalCustomerSnapshotView.as_view(),name='internal-customer-snapshot'),
 path("customers/",CustomerListCreateAPIView.as_view(),name="customer-list-create"),
 path("customers/<int:pk>/",CustomerDetailAPIView.as_view(),name="customer-detail"),
 path("suppliers/",SupplierListCreateAPIView.as_view(),name="supplier-list-create"),
 path("suppliers/<int:pk>/",SupplierDetailAPIView.as_view(),name="supplier-detail"),
]
