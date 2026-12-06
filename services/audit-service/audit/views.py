from django.utils.dateparse import parse_date
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny, BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema

from .models import AuditEvent
from .serializers import AuditEventListResponseSerializer


class HealthView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"service": "audit-service", "status": "ok"})


class CanViewAuditLogs(BasePermission):
    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and "VIEW_AUDIT_LOGS" in user.permissions)


def _positive_int(params, name):
    raw = params.get(name)
    if raw in (None, ""):
        return None
    try:
        value = int(raw)
        if value <= 0:
            raise ValueError
    except (TypeError, ValueError):
        raise ValidationError({name: "Must be a positive integer."})
    return value


def _serialize(event):
    return {
        "id": event.id,
        "event_id": str(event.event_id),
        "service": event.source_service,
        "company_id": event.company_id,
        "actor_id": event.actor_id,
        "actor_email": event.actor_email,
        "action": event.action,
        "resource": event.resource,
        "method": event.method,
        "path": event.path,
        "status_code": event.status_code,
        "request_id": event.request_id,
        "ip_address": event.ip_address,
        "user_agent": event.user_agent,
        "metadata": event.metadata,
        "created_at": event.occurred_at,
    }


class AuditEventListView(APIView):
    """Company-scoped, newest-first audit trail.

    Filters: ``action`` (contains), ``service``, ``actor_id``, ``method``,
    ``date_from``/``date_to`` (YYYY-MM-DD), ``limit`` (1-200) and ``offset``.
    """

    permission_classes = [CanViewAuditLogs]

    @extend_schema(
        summary="List the company's audit events, newest first",
        parameters=[
            OpenApiParameter("action", str, description="Case-insensitive substring of the action."),
            OpenApiParameter("service", str, description="Exact source service name, e.g. sales or auth."),
            OpenApiParameter("actor_id", int, description="User id of the actor (positive integer)."),
            OpenApiParameter("method", str, description="HTTP method, e.g. POST (case-insensitive)."),
            OpenApiParameter("date_from", OpenApiTypes.DATE, description="First day included (YYYY-MM-DD)."),
            OpenApiParameter("date_to", OpenApiTypes.DATE, description="Last day included (YYYY-MM-DD)."),
            OpenApiParameter("limit", int, default=50, description="Page size, 1 to 200."),
            OpenApiParameter("offset", int, default=0, description="Events to skip, 0 to 100000."),
        ],
        responses={
            200: AuditEventListResponseSerializer,
            400: OpenApiResponse(OpenApiTypes.OBJECT, description="Invalid filter, keyed by parameter name."),
        },
    )
    def get(self, request):
        params = request.query_params
        queryset = AuditEvent.objects.filter(company_id=request.user.company_id)

        action = params.get("action")
        if action:
            queryset = queryset.filter(action__icontains=action[:120])
        service = params.get("service")
        if service:
            queryset = queryset.filter(source_service=service[:60])
        method = params.get("method")
        if method:
            queryset = queryset.filter(method=method.upper()[:10])
        actor_id = _positive_int(params, "actor_id")
        if actor_id:
            queryset = queryset.filter(actor_id=actor_id)

        date_from, date_to = params.get("date_from"), params.get("date_to")
        start = parse_date(date_from) if date_from else None
        end = parse_date(date_to) if date_to else None
        if (date_from and start is None) or (date_to and end is None):
            raise ValidationError({"date": "Use YYYY-MM-DD for date_from and date_to."})
        if start and end and start > end:
            raise ValidationError({"date_to": "Must be on or after date_from."})
        if start:
            queryset = queryset.filter(occurred_at__date__gte=start)
        if end:
            queryset = queryset.filter(occurred_at__date__lte=end)

        try:
            limit = int(params.get("limit", 50))
        except (TypeError, ValueError):
            raise ValidationError({"limit": "A valid integer is required."})
        if not 1 <= limit <= 200:
            raise ValidationError({"limit": "Must be between 1 and 200."})

        try:
            offset = int(params.get("offset", 0))
        except (TypeError, ValueError):
            raise ValidationError({"offset": "A valid integer is required."})
        if not 0 <= offset <= 100_000:
            raise ValidationError({"offset": "Must be between 0 and 100000."})

        events = list(queryset[offset: offset + limit + 1])
        has_more = len(events) > limit
        events = events[:limit]
        return Response({
            "count": len(events),
            "offset": offset,
            "has_more": has_more,
            "results": [_serialize(event) for event in events],
        })
