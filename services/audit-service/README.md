# Audit Service

Owns the company-scoped, append-only audit trail for every StockFlowAI service. It replaces the legacy monolith `auditlog` app.

## How events arrive

```
client ──► gateway ──► any service (auth, catalog, crm, inventory, sales, purchases, documents)
                          │  AuditOutboxMiddleware (services/eventing/audit.py)
                          ▼
                    local event_outbox row  (event_type = audit.<service>.api_mutation)
                          │  <service>-outbox-worker / <service>-audit-outbox-worker
                          ▼
              RabbitMQ  stockflow.events  ──►  queue stockflow.audit (binding audit.#)
                                                     │  audit-event-consumer (consume_events)
                                                     ▼
                                            audit-db.audit_events (append-only)
```

* Only authenticated `POST`/`PUT`/`PATCH`/`DELETE` requests under `/api/` are recorded. `/internal/` service-to-service calls, reads and anonymous requests are skipped.
* Request and response bodies are **never** stored. Recorded fields: service, company, actor id/email, action, resource, method, path, status code, request id (from the gateway `X-Request-ID`), client IP (gateway `X-Real-IP`), user agent, timestamp.
* The middleware writes after the response is produced. A failure to enqueue is logged and never changes the business response. Audit capture is therefore *at-least-once after the outbox write* but not atomic with the business transaction, the same guarantee the monolith had.
* The consumer uses the shared Inbox (`event_inbox`) plus a unique `event_id`, so a redelivered message is stored once. `AuditEvent.save()`/`delete()` refuse to modify existing rows.

## API

`GET /api/audit/events/` requires the `VIEW_AUDIT_LOGS` permission and only returns the caller's company.

| Query parameter | Meaning |
|---|---|
| `service` | Exact source service (`sales`, `catalog`, `legacy-monolith`, ...) |
| `action` | Case-insensitive contains match |
| `method` | `POST`, `PUT`, `PATCH`, `DELETE` |
| `actor_id` | Positive integer |
| `date_from`, `date_to` | `YYYY-MM-DD`, inclusive |
| `limit` | 1–200, default 50 |
| `offset` | 0–100000, default 0 |

Response: `{count, offset, has_more, results: [...]}`. Each result keeps the legacy field names (`created_at` is the time the request happened) and adds `event_id`, `service` and `actor_email`.

`GET /health/` is the unauthenticated liveness probe.

## Legacy import

```bash
docker compose --env-file .env -f infra/docker-compose.microservices.yml exec audit-service \
  python manage.py import_legacy_audit --dry-run
```

Set `LEGACY_AUDIT_DB_NAME/USER/PASSWORD/HOST/PORT` to the monolith `default` database (opened read-only). Each legacy row receives a deterministic UUID, so the import can be re-run safely. Imported rows have `service = legacy-monolith` and keep `legacy_id` in `metadata`.

## Runtime

| Container | Command |
|---|---|
| `audit-db` | PostgreSQL 16 (`stockflow_audit`) |
| `audit-service` | `migrate` + gunicorn |
| `audit-event-consumer` | `python manage.py consume_events` (queue `stockflow.audit`) |
| `auth-/catalog-/crm-/documents-audit-outbox-worker` | `publish_outbox --loop` for services that had no domain outbox worker |

Inventory, Sales and Purchases audit events ride on their existing outbox workers.

Required env: `AUDIT_DB_PASSWORD`, `AUDIT_DJANGO_SECRET_KEY` (see `.env.example`).

## Tests

```bash
docker compose --env-file .env -f infra/docker-compose.microservices.yml exec audit-service python manage.py test
```

Covers idempotent delivery, payload validation, append-only enforcement, tenant scoping, permission check, filters, pagination and the middleware capture rules.
