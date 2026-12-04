from django.urls import include, path
from catalog.views import HealthView

urlpatterns = [
    path("health/", HealthView.as_view()),
    path("api/catalog/", include("catalog.urls")),
]
