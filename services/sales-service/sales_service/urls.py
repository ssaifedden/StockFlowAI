from django.urls import include,path
from sales.views import HealthView
urlpatterns=[path("health/",HealthView.as_view()),path("api/sales/",include("sales.urls"))]
