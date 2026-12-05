from django.urls import include,path
from sales.views import HealthView
urlpatterns=[path("health/",HealthView.as_view()),path("api/sales/",include("sales.urls"))]

from stockflow_common.urls import service_urls  # noqa: E402

urlpatterns += service_urls("sales")
