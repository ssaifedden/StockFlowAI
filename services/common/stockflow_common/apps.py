from django.apps import AppConfig


class StockflowCommonConfig(AppConfig):
    name = "stockflow_common"

    def ready(self):
        # Register drf-spectacular extensions.
        from . import openapi  # noqa: F401
