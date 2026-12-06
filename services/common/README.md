# stockflow_common

Small Django app shared by every service (copied into each image, like `services/eventing`).

| Module | Provides |
|---|---|
| `authentication.py` | `AuthServiceAuthentication`: checks `Authorization: Token …` with Auth Service (`/api/auth/internal/introspect/`) and gives DRF a `Principal` (company, roles, permissions). Active answers are reused for `AUTH_INTROSPECTION_CACHE_SECONDS` (default 30, 0 = off; tokens stored only as SHA-256 hashes, at most 5,000 per process). Rejected tokens are never cached. Unauthenticated requests get 401, so the frontend signs the user out. |
| `permissions.py` | `HasRequiredPermission` (view sets `required_permission`; a view without one is refused) and `RolePermissionRequiredMixin` (`permission_map = {"read": …, "write": …}`) |
| `pagination.py` | `OptionalPageNumberPagination`: pages only when `?page` or `?page_size` is sent (max 200), otherwise a plain list |
| `health.py` | `ReadinessView`: checks the service database, returns 200 or 503 |
| `openapi.py` | drf-spectacular glue: token auth scheme for `AuthServiceAuthentication`, hook that hides `/internal/` endpoints |
| `urls.py` | `service_urls(prefix)`: mounts `GET /api/<prefix>/health/`, `GET /api/<prefix>/schema/` and `GET /metrics` |
| `metrics.py` | Prometheus: `PrometheusMetricsMiddleware` (requests and latency labelled by URL **pattern**), outbox/saga gauges read at scrape time, `GET /metrics` on the service port only (gateway answers 404). Dashboard and setup: [`infra/monitoring/README.md`](../../infra/monitoring/README.md) |
| `gunicorn_conf.py` | `gunicorn --config python:stockflow_common.gunicorn_conf`: sets `PROMETHEUS_MULTIPROC_DIR` (emptied at start) so `/metrics` sums every gunicorn worker |

Each service sets `SERVICE_NAME`, `SPECTACULAR_SETTINGS` and adds `stockflow_common` and `drf_spectacular` to `INSTALLED_APPS` (see the "Shared platform endpoints" block at the end of each `settings.py`, which also puts `stockflow_common.metrics.PrometheusMetricsMiddleware` first in `MIDDLEWARE`).

Every service except Auth uses `stockflow_common.authentication.AuthServiceAuthentication` in `REST_FRAMEWORK["DEFAULT_AUTHENTICATION_CLASSES"]`. Auth Service keeps its own token check and its database-backed `HasPermissionCode`.

**Cache trade-off:** after a logout, a new sign-in (which replaces the old token) or a role change, another service may accept the old answer for up to `AUTH_INTROSPECTION_CACHE_SECONDS`.
