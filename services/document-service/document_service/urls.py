from django.urls import include, path
from documents.views import HealthView

urlpatterns = [
    path("health/", HealthView.as_view()),
    path("api/documents/", include("documents.urls")),
]
