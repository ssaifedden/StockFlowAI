import logging
import uuid

from .models import AuditEvent


logger = logging.getLogger(__name__)


class AuditLogMiddleware:
    """
    Capture authenticated API mutations after the response.

    Request/response bodies are deliberately not stored because they may contain
    passwords, tokens, personal data, or financial details.
    """

    MUTATING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        self._record(request, response)
        return response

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
        request_id = (
            request.headers.get("X-Request-ID", "")[:100]
            or str(uuid.uuid4())
        )
        forwarded_for = request.headers.get("X-Forwarded-For", "")
        ip_address = (
            forwarded_for.split(",")[0].strip()
            if forwarded_for
            else getattr(request, "META", {}).get("REMOTE_ADDR")
        )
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
                ip_address=ip_address or None,
                user_agent=request.headers.get("User-Agent", "")[:500],
                metadata={"status_code": response.status_code},
            )
        except Exception:
            # Auditing must never turn a completed business response into a 500.
            logger.exception("Could not persist API audit event")
