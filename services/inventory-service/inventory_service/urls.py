from django.urls import include,path
from inventory.views import HealthView
urlpatterns=[path("health/",HealthView.as_view()),path("api/inventory/",include("inventory.urls"))]
