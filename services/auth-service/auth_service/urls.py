from django.urls import include, path
from accounts.views import HealthView

urlpatterns = [
    path("health/", HealthView.as_view(), name="health"),
    path("api/auth/", include("accounts.urls")),
]

from stockflow_common.urls import service_urls  # noqa: E402

urlpatterns += service_urls("auth")
