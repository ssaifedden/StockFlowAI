from django.urls import path
from .views import CustomerListCreateAPIView,CustomerDetailAPIView,SupplierListCreateAPIView,SupplierDetailAPIView
urlpatterns=[
 path("customers/",CustomerListCreateAPIView.as_view(),name="customer-list-create"),
 path("customers/<int:pk>/",CustomerDetailAPIView.as_view(),name="customer-detail"),
 path("suppliers/",SupplierListCreateAPIView.as_view(),name="supplier-list-create"),
 path("suppliers/<int:pk>/",SupplierDetailAPIView.as_view(),name="supplier-detail"),
]
