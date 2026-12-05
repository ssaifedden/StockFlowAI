from django.urls import include, path
from crm.views import HealthView
urlpatterns = [path("health/", HealthView.as_view()), path("api/crm/", include("crm.urls"))]

from stockflow_common.urls import service_urls  # noqa: E402

urlpatterns += service_urls("crm")
