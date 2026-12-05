from django.urls import include,path
from inventory.views import HealthView
urlpatterns=[path("health/",HealthView.as_view()),path("api/inventory/",include("inventory.urls"))]

from stockflow_common.urls import service_urls  # noqa: E402

urlpatterns += service_urls("inventory")
