from django.urls import path

from .views import AuditEventListAPIView


urlpatterns = [
    path("events/", AuditEventListAPIView.as_view(), name="audit-event-list"),
]
