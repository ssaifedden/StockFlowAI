from django.urls import include, path

from audit.views import HealthView

urlpatterns = [
    path("health/", HealthView.as_view()),
    path("api/audit/", include("audit.urls")),
]

from stockflow_common.urls import service_urls  # noqa: E402

urlpatterns += service_urls("audit")
