from django.urls import include, path
from accounts.views import HealthView

urlpatterns = [
    path("health/", HealthView.as_view(), name="health"),
    path("api/auth/", include("accounts.urls")),
]
