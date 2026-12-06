# Monitoring: Prometheus + Grafana

Opt-in overlay (`infra/docker-compose.monitoring.yml`) that adds two containers to the normal stack:

| Container | Role | URL (this machine only) |
|---|---|---|
| Prometheus | scrapes the metrics every 15 s and keeps 7 days | <http://127.0.0.1:9090> |
| Grafana | shows the "StockFlowAI overview" dashboard | <http://127.0.0.1:3000> (user `admin`) |

```
10 Django services  GET /metrics (port 8000) ─┐
RabbitMQ plugin     GET :15692/metrics       ─┼─► Prometheus ─► Grafana
                                               (Docker network only, never through the gateway)
```

## Start it

1. Add a Grafana admin password to `.env` (any long random value):

   ```
   GRAFANA_ADMIN_PASSWORD=<your password>
   ```

   Compose refuses to start the overlay without it. Grafana stores the password in its volume the
   first time it starts; to change it later, run
   `docker compose ... exec grafana grafana cli admin reset-admin-password <new>`.

2. Start the stack with both files:

   ```powershell
   $env:COMPOSE_BAKE = "false"
   docker compose --env-file .env -f infra/docker-compose.microservices.yml -f infra/docker-compose.monitoring.yml up -d --wait
   ```

   Without the second `-f` the stack runs exactly as before, without monitoring.

3. Open <http://127.0.0.1:3000>, sign in as `admin`. The dashboard opens as the home page
   (also under Dashboards → StockFlowAI → *StockFlowAI overview*).

Check the scrape targets at <http://127.0.0.1:9090/targets>: the 10 services and the two RabbitMQ jobs
should all be **UP**.

## Where the numbers come from

| Metric | Type | Source |
|---|---|---|
| `stockflow_http_requests_total{service,method,route,status}` | counter | middleware in `services/common/stockflow_common/metrics.py`, every request |
| `stockflow_http_request_duration_seconds{service,method,route}` | histogram | same middleware |
| `stockflow_outbox_backlog{service}` | gauge | `event_outbox` rows not yet published (and not dead-lettered), read at scrape time |
| `stockflow_outbox_oldest_age_seconds{service}` | gauge | age of the oldest of those rows (0 when empty) |
| `stockflow_outbox_dead_lettered{service}` | gauge | outbox rows abandoned after too many attempts |
| `stockflow_saga_executions{service,status}` | gauge | `saga_executions` rows per status (PENDING, RUNNING, RETRY, COMPLETED, FAILED) |
| `rabbitmq_detailed_queue_messages{queue}`, `rabbitmq_detailed_queue_consumers{queue}` | gauge | RabbitMQ `rabbitmq_prometheus` plugin (enabled in the official image) |
| `up{job="stockflow-services"}` | gauge | Prometheus itself: 1 if the last scrape worked |

Design choices worth explaining:

- **`route` is the URL pattern**, e.g. `api/sales/orders/<int:pk>/`, never the real path. Otherwise every
  order id would create a new time series. Paths that match no pattern are counted under `<unmatched>`.
  Docker health probes (`/health/`) and `/metrics` itself are not counted.
- **Gunicorn multiprocess mode.** Each service runs 2–3 gunicorn worker processes. Each worker writes its
  counters to files in `PROMETHEUS_MULTIPROC_DIR` (`/tmp/stockflow-prometheus`), and `/metrics` adds up
  the files, so the answer is the same whichever worker serves the scrape. `stockflow_common/gunicorn_conf.py`
  sets the variable, empties the directory when the container starts and cleans up when a worker exits.
- **Database gauges are computed at scrape time** (two small `COUNT` queries every 15 s), so they are always
  exact and need no background job.
- **`/metrics` is private.** It is only on the service port inside the Docker network; the gateway answers
  404 for `/metrics` and `/api/<service>/metrics`. Prometheus and Grafana listen on 127.0.0.1 only.

## The dashboard, panel by panel

| Panel | Question it answers | Healthy value |
|---|---|---|
| Services up | Are all 10 services answering? | 10 (green) |
| Failed sagas | Did a cross-service operation (sale confirmation, goods receipt, return) give up? | 0 |
| Outbox backlog (all services) | Are events stuck before RabbitMQ? | 0, or a short blip |
| Messages waiting in RabbitMQ | Are consumers keeping up? | close to 0 |
| Requests per second by service | Which service does the work right now? | follows the clicks |
| Error rate (5xx) by service | Share of requests that crashed on the server | 0 % (red line at 1 %) |
| p95 latency by service | 95 % of requests are faster than this | well under 0.5 s |
| Top routes | Most called endpoints over the time range | — |
| Outbox backlog by service | Which service's outbox is waiting (dashed: dead-lettered) | back to 0 in seconds |
| Oldest unpublished event age | How late the oldest waiting event is | 0 s |
| Saga status | Sagas per status; **FAILED in red**, RETRY in orange | FAILED = 0 |
| Queue depth | Messages per RabbitMQ queue (`*.dead` = failed messages) | near 0 |
| Consumers per queue | Is each consumer container connected? | ≥ 1 on main queues |

## Demo script (5 minutes)

1. Open the dashboard next to the app. Point out "Services up = 10" and the targets page.
2. Use the app (create a sale, confirm it, receive a purchase order). *Requests per second* and
   *Top routes* move; the route column shows patterns such as `api/sales/orders/<int:pk>/confirm/`.
3. Show the event flow: confirm a sale, the *Outbox backlog* blips and returns to 0, the *Saga status*
   COMPLETED bar grows.
4. Show resilience: `docker compose ... stop sales-outbox-worker`, confirm a sale, the sales backlog and
   *Oldest unpublished event age* rise. `start` the worker again: both drop back to 0, no event lost.
5. Same idea for RabbitMQ consumers: stop `reporting-event-consumer`; its *Consumers per queue* line
   drops to 0 and `stockflow.reporting` *Queue depth* grows until it is restarted.

Useful PromQL (Prometheus → Graph):

```promql
sum by (service) (rate(stockflow_http_requests_total[5m]))
histogram_quantile(0.95, sum by (service, le) (rate(stockflow_http_request_duration_seconds_bucket[5m])))
stockflow_saga_executions{status="FAILED"}
```

## Files

```
infra/docker-compose.monitoring.yml                    the overlay (Prometheus, Grafana, their volumes)
infra/monitoring/prometheus.yml                        scrape targets
infra/monitoring/grafana/provisioning/datasources/     Prometheus datasource (uid "prometheus")
infra/monitoring/grafana/provisioning/dashboards/      loads the dashboards folder below
infra/monitoring/grafana/dashboards/stockflow-overview.json   the dashboard (read-only in the UI)
services/common/stockflow_common/metrics.py            middleware, DB collector, /metrics view
services/common/stockflow_common/gunicorn_conf.py      multiprocess setup for gunicorn
```

To change the dashboard, edit it in Grafana, export the JSON (Share → Export) and replace
`stockflow-overview.json`; it is provisioned read-only so the file stays the source of truth.
