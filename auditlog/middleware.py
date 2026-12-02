import ipaddress
import logging
import uuid

from .models import AuditEvent


logger = logging.getLogger(__name__)


class AuditLogMiddleware:
    """Capture authenticated API mutations without storing request/response bodies."""

    MUTATING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        self._record(request, response)
        return response

    @staticmethod
    def _client_ip(request):
        # REMOTE_ADDR is server-observed; X-Forwarded-For is client-controllable
        # unless a trusted-proxy chain is explicitly configured.
        candidate = getattr(request, "META", {}).get("REMOTE_ADDR")
        if not candidate:
            return None
        try:
            return str(ipaddress.ip_address(candidate))
        except ValueError:
            return None

    def _record(self, request, response):
        if not request.path.startswith("/api/"):
            return
        if request.method.upper() not in self.MUTATING_METHODS:
            return
        user = getattr(request, "user", None)
        if not user or not getattr(user, "is_authenticated", False):
            return
        company_id = getattr(user, "company_id", None)
        if not company_id:
            return
        path_parts = [part for part in request.path.strip("/").split("/") if part]
        resource = "/".join(path_parts[:3])[:160]
        method = request.method.upper()
        action = f"API.{method} {resource}"[:120]
        request_id = request.headers.get("X-Request-ID", "")[:100] or str(uuid.uuid4())
        try:
            AuditEvent.objects.using("default").create(
                company_id=company_id,
                actor_id=getattr(user, "pk", None),
                action=action,
                resource=resource,
                method=method,
                path=request.path[:500],
                status_code=response.status_code,
                request_id=request_id,
                ip_address=self._client_ip(request),
                user_agent=request.headers.get("User-Agent", "")[:500],
                metadata={"status_code": response.status_code},
            )
        except Exception:
            # Auditing must never turn a completed business response into a 500.
            logger.exception("Could not persist API audit event")
