from django.urls import include, path

from audit.views import HealthView

urlpatterns = [
    path("health/", HealthView.as_view()),
    path("api/audit/", include("audit.urls")),
]
