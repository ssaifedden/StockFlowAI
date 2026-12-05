from django.urls import include,path
from purchases.views import HealthView
urlpatterns=[path('health/',HealthView.as_view()),path('api/purchases/',include('purchases.urls'))]

from stockflow_common.urls import service_urls  # noqa: E402

urlpatterns += service_urls("purchases")
