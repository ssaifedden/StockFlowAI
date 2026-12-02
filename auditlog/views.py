from django.utils.dateparse import parse_date
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import RolePermissionRequiredMixin
from .models import AuditEvent


class AuditEventListAPIView(RolePermissionRequiredMixin, APIView):
    permission_map = {"read": "VIEW_AUDIT_LOGS"}

    def get(self, request):
        queryset = AuditEvent.objects.using("default").filter(
            company_id=request.user.company_id
        )

        action = request.query_params.get("action")
        if action:
            queryset = queryset.filter(action__icontains=action[:120])

        actor_id = request.query_params.get("actor_id")
        if actor_id:
            try:
                actor_id = int(actor_id)
                if actor_id <= 0:
                    raise ValueError
            except (TypeError, ValueError):
                raise ValidationError({"actor_id": "Must be a positive integer."})
            queryset = queryset.filter(actor_id=actor_id)

        date_from = request.query_params.get("date_from")
        date_to = request.query_params.get("date_to")
        start = parse_date(date_from) if date_from else None
        end = parse_date(date_to) if date_to else None
        if (date_from and start is None) or (date_to and end is None):
            raise ValidationError({"date": "Use YYYY-MM-DD for date_from and date_to."})
        if start and end and start > end:
            raise ValidationError({"date_to": "Must be on or after date_from."})
        if start:
            queryset = queryset.filter(created_at__date__gte=start)
        if end:
            queryset = queryset.filter(created_at__date__lte=end)

        try:
            limit = int(request.query_params.get("limit", 50))
        except (TypeError, ValueError):
            raise ValidationError({"limit": "A valid integer is required."})
        if not 1 <= limit <= 200:
            raise ValidationError({"limit": "Must be between 1 and 200."})

        events = queryset[:limit]
        return Response({
            "count": len(events),
            "results": [
                {
                    "id": event.id,
                    "company_id": event.company_id,
                    "actor_id": event.actor_id,
                    "action": event.action,
                    "resource": event.resource,
                    "method": event.method,
                    "path": event.path,
                    "status_code": event.status_code,
                    "request_id": event.request_id,
                    "ip_address": event.ip_address,
                    "user_agent": event.user_agent,
                    "metadata": event.metadata,
                    "created_at": event.created_at,
                }
                for event in events
            ],
        }, status=status.HTTP_200_OK)
