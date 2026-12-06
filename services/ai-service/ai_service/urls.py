from django.urls import include, path

from ai.views import HealthView

urlpatterns = [
    path("health/", HealthView.as_view()),
    path("api/ai/", include("ai.urls")),
]

from stockflow_common.urls import service_urls  # noqa: E402

urlpatterns += service_urls("ai")
