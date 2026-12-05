from django.urls import path
from .views import CategoryListCreateView, CategoryDetailView, ProductListCreateView, ProductDetailView, InternalProductValidationView, InternalProductSnapshotView

urlpatterns = [
    path("internal/product/<int:product_id>/", InternalProductSnapshotView.as_view(), name="internal-product-snapshot"),
    path("internal/validate-product/<int:product_id>/", InternalProductValidationView.as_view(), name="internal-product-validation"),
    path("categories/", CategoryListCreateView.as_view(), name="category-list-create"),
    path("categories/<int:pk>/", CategoryDetailView.as_view(), name="category-detail"),
    path("products/", ProductListCreateView.as_view(), name="product-list-create"),
    path("products/<int:pk>/", ProductDetailView.as_view(), name="product-detail"),
]
