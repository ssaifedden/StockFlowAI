from drf_spectacular.extensions import OpenApiAuthenticationExtension


class AuthServiceTokenScheme(OpenApiAuthenticationExtension):
    """Describe every service's ``AuthServiceAuthentication`` as a Token header.

    Each service defines its own class with this name, so match by name rather
    than by import path.
    """

    target_class = "rest_framework.authentication.BaseAuthentication"
    name = "TokenAuth"

    @classmethod
    def _matches(cls, target) -> bool:
        target_class = target if isinstance(target, type) else target.__class__
        return target_class.__name__ == "AuthServiceAuthentication"

    def get_security_definition(self, auto_schema):
        return {
            "type": "apiKey",
            "in": "header",
            "name": "Authorization",
            "description": 'Token issued by POST /api/auth/login/. Send it as "Token <key>".',
        }


def hide_internal_endpoints(endpoints, **kwargs):
    """Keep only the public business API in the docs.

    Drops service-to-service ``/internal/`` endpoints (blocked at the gateway)
    and container probes such as ``/health/`` that are not under ``/api/``.
    """
    return [
        endpoint
        for endpoint in endpoints
        if endpoint[0].startswith("/api/") and "/internal/" not in endpoint[0]
    ]
