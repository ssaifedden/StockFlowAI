
from django.contrib import admin
from django.urls import path, include
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

urlpatterns = [
    path('admin/', admin.site.urls),

    # Authentication Service
    path('api/auth/', include('accounts.urls')),

    # Catalog Service
    path('api/catalog/', include('catalog.urls')),

    # Inventory Service
    path('api/inventory/', include('inventory.urls')),

    # CRM Service
    path('api/crm/', include('crm.urls')),

    # Sales Service
    path('api/sales/', include('sales.urls')),

    # Procurement Service
    path('api/purchases/', include('purchases.urls')),

    # Reporting and analytics
    path('api/reports/', include('reports.urls')),

    # Audit trail
    path('api/audit/', include('auditlog.urls')),

    # Operational health checks
    path('api/health/', include('healthcheck.urls')),

    # OpenAPI schema and interactive API reference
    path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
    path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui'),
]
