from django.urls import include, path
from catalog.views import HealthView

urlpatterns = [
    path("health/", HealthView.as_view()),
    path("api/catalog/", include("catalog.urls")),
]

from stockflow_common.urls import service_urls  # noqa: E402

urlpatterns += service_urls("catalog")
