from django.urls import include, path
from crm.views import HealthView
urlpatterns = [path("health/", HealthView.as_view()), path("api/crm/", include("crm.urls"))]
