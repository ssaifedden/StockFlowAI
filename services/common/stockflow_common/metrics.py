"""Prometheus metrics shared by every service.

Three pieces:

* ``PrometheusMetricsMiddleware`` counts HTTP requests and times them. The
  ``route`` label is the Django URL pattern (``api/sales/orders/<int:pk>/``),
  never the raw path, so the number of time series stays bounded.
* ``EventingStateCollector`` reads the outbox and saga tables **when Prometheus
  scrapes** (no background job). It only reports models whose app is installed.
* ``metrics_view`` serves everything at ``GET /metrics`` on the service port.
  The gateway returns 404 for it: Prometheus scrapes the containers directly.

Gunicorn runs several worker processes, each with its own memory. In that case
``stockflow_common.gunicorn_conf`` sets ``PROMETHEUS_MULTIPROC_DIR`` and every
worker writes its counters to files there; ``/metrics`` adds them up, whichever
worker answers. Without the variable (tests, management commands) the counters
simply live in the current process.
"""
import logging
import os
import time

from django.apps import apps
from django.conf import settings
from django.http import HttpResponse
from django.utils import timezone
from django.views.decorators.http import require_GET
from prometheus_client import CONTENT_TYPE_LATEST, REGISTRY, CollectorRegistry, Counter, Histogram, generate_latest
from prometheus_client.core import GaugeMetricFamily

logger = logging.getLogger(__name__)

UNMATCHED_ROUTE = "<unmatched>"  # 404s that match no URL pattern share one label
KNOWN_METHODS = {"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"}
# Container probes and Prometheus itself would drown the business traffic.
SKIPPED_ROUTES = {"metrics", "health/"}

HTTP_REQUESTS = Counter(
    "stockflow_http_requests_total",
    "HTTP requests handled, by URL pattern and status code.",
    ["service", "method", "route", "status"],
)
HTTP_DURATION = Histogram(
    "stockflow_http_request_duration_seconds",
    "Time spent handling an HTTP request, by URL pattern.",
    ["service", "method", "route"],
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
)


def service_name():
    return getattr(settings, "SERVICE_NAME", "unknown-service")


def route_label(request):
    """URL pattern that served the request, or a fixed label when none matched."""
    match = getattr(request, "resolver_match", None)
    return (match.route or UNMATCHED_ROUTE) if match else UNMATCHED_ROUTE


class PrometheusMetricsMiddleware:
    """Placed first in ``MIDDLEWARE`` so the timing covers the whole stack."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        started = time.perf_counter()
        status = 500  # kept if the view raises past every other middleware
        try:
            response = self.get_response(request)
            status = response.status_code
            return response
        finally:
            route = route_label(request)
            if route not in SKIPPED_ROUTES:
                method = request.method if request.method in KNOWN_METHODS else "OTHER"
                service = service_name()
                HTTP_REQUESTS.labels(service, method, route, str(status)).inc()
                HTTP_DURATION.labels(service, method, route).observe(time.perf_counter() - started)


class EventingStateCollector:
    """Outbox backlog and saga counts, read from this service's database at scrape time."""

    def collect(self):
        if not apps.is_installed("eventing"):
            return
        try:
            yield from self._outbox()
            yield from self._sagas()
        except Exception:  # a database hiccup must not break the HTTP metrics
            logger.exception("Could not read eventing state for /metrics")

    def _outbox(self):
        from django.db.models import Min

        from eventing.models import OutboxEvent

        service = service_name()
        # Dead-lettered rows are never retried: they are reported apart.
        pending = OutboxEvent.objects.filter(published_at__isnull=True, dead_lettered_at__isnull=True)
        stats = pending.aggregate(oldest=Min("occurred_at"))
        backlog = GaugeMetricFamily(
            "stockflow_outbox_backlog", "Outbox events not yet published to RabbitMQ.", labels=["service"]
        )
        backlog.add_metric([service], pending.count())
        age = GaugeMetricFamily(
            "stockflow_outbox_oldest_age_seconds",
            "Age of the oldest unpublished outbox event (0 when the backlog is empty).",
            labels=["service"],
        )
        age.add_metric([service], (timezone.now() - stats["oldest"]).total_seconds() if stats["oldest"] else 0.0)
        dead = GaugeMetricFamily(
            "stockflow_outbox_dead_lettered", "Outbox events abandoned after too many attempts.", labels=["service"]
        )
        dead.add_metric(
            [service], OutboxEvent.objects.filter(published_at__isnull=True, dead_lettered_at__isnull=False).count()
        )
        return [backlog, age, dead]

    def _sagas(self):
        from django.db.models import Count

        from eventing.models import SagaExecution

        counts = dict.fromkeys(SagaExecution.Status.values, 0)  # every status, even when 0
        for row in SagaExecution.objects.values("status").annotate(total=Count("id")):
            counts[row["status"]] = row["total"]
        sagas = GaugeMetricFamily(
            "stockflow_saga_executions", "Saga executions stored in this service, by status.",
            labels=["service", "status"],
        )
        for status, total in counts.items():
            sagas.add_metric([service_name(), status], total)
        return [sagas]


class _CurrentProcess:
    """Single-process mode: expose the default registry (this process only)."""

    def collect(self):
        return REGISTRY.collect()


def render_metrics():
    registry = CollectorRegistry()
    if os.environ.get("PROMETHEUS_MULTIPROC_DIR"):
        from prometheus_client import multiprocess

        multiprocess.MultiProcessCollector(registry)  # sums every worker's files
    else:
        registry.register(_CurrentProcess())
    registry.register(EventingStateCollector())
    return generate_latest(registry)


@require_GET
def metrics_view(request):
    return HttpResponse(render_metrics(), content_type=CONTENT_TYPE_LATEST)
