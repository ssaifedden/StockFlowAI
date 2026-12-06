from django.urls import path

from .views import ForecastView, ReplenishmentView

urlpatterns = [
    path("replenishment/", ReplenishmentView.as_view(), name="ai-replenishment"),
    path("forecast/<int:product_id>/", ForecastView.as_view(), name="ai-forecast"),
]
