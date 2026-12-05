from django.urls import include, path
from documents.views import HealthView

urlpatterns = [
    path("health/", HealthView.as_view()),
    path("api/documents/", include("documents.urls")),
]

from stockflow_common.urls import service_urls  # noqa: E402

urlpatterns += service_urls("documents")
