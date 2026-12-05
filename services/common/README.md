# stockflow_common

Small Django app shared by every service (copied into each image, like `services/eventing`).

| Module | Provides |
|---|---|
| `health.py` | `ReadinessView`: checks the service database, returns 200 or 503 |
| `openapi.py` | drf-spectacular glue: token auth scheme for `AuthServiceAuthentication`, hook that hides `/internal/` endpoints |
| `urls.py` | `service_urls(prefix)`: mounts `GET /api/<prefix>/health/` and `GET /api/<prefix>/schema/` |

Each service sets `SERVICE_NAME`, `SPECTACULAR_SETTINGS` and adds `stockflow_common` and `drf_spectacular` to `INSTALLED_APPS` (see the "Shared platform endpoints" block at the end of each `settings.py`).
