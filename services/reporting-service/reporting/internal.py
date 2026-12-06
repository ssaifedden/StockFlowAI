"""Service-to-service read access to the event history kept by Reporting.

Used by services that start after events were published (e.g. the AI Service
backfilling its projections). Protected by the shared service secret and
blocked at the gateway, like every other ``/internal/`` route.
"""
import hmac

from django.conf import settings
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import EventFact

MAX_PAGE = 1000


class InternalEventFactsView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        secret = settings.AUTH_SERVICE_SHARED_SECRET
        supplied = request.headers.get("X-Service-Token", "")
        if not secret or not hmac.compare_digest(supplied, secret):
            raise PermissionDenied("A valid service token is required.")
        try:
            after_id = int(request.query_params.get("after_id", 0))
            limit = min(MAX_PAGE, max(1, int(request.query_params.get("limit", 500))))
        except ValueError:
            raise ValidationError({"detail": "after_id and limit must be integers."})
        types = [t for t in request.query_params.get("types", "").split(",") if t]

        queryset = EventFact.objects.filter(id__gt=after_id).order_by("id")
        if types:
            queryset = queryset.filter(event_type__in=types)
        rows = list(queryset[:limit])
        return Response(
            {
                "results": [
                    {
                        "id": fact.id,
                        "event_id": str(fact.event_id),
                        "event_type": fact.event_type,
                        "occurred_at": fact.occurred_at.isoformat(),
                        "payload": fact.payload,
                    }
                    for fact in rows
                ],
                "next_after_id": rows[-1].id if len(rows) == limit else None,
            }
        )
