# Reporting Service

The Reporting Service owns its PostgreSQL database and builds read models exclusively from RabbitMQ domain events. It does not query Sales, Inventory, Purchases, Catalog, CRM, or Auth databases.

## Run

Configure REPORTING_DB_*, DJANGO_SECRET_KEY, AUTH_SERVICE_URL, AUTH_SERVICE_SHARED_SECRET, RABBITMQ_URL, EVENT_QUEUE, EVENT_CONSUMER_NAME, EVENT_ROUTING_KEYS, and EVENT_HANDLER. Run migrations, start Gunicorn, and run `python manage.py consume_events` as a separate worker.

Optional consumer reliability settings:
- `EVENT_MAX_RETRY_ATTEMPTS` (default: 5): number of delayed retries after the first failed processing attempt.
- `EVENT_RETRY_DELAY_MS` (default: 30000): delay between attempts, in milliseconds (minimum 1000).
- Failed messages are published durably to `<EVENT_QUEUE>.dead` after the retry budget is exhausted. Inspect and replay dead-lettered messages only after correcting the underlying failure.
- The worker confirms retry/dead-letter publication before acknowledging the original delivery. A failed publish leaves the original delivery unacknowledged for RabbitMQ redelivery.
- Inbox uniqueness makes successfully processed duplicate deliveries idempotent. Do not delete Inbox records as a routine retry mechanism.

## API

- GET /api/reports/dashboard/
- GET /api/reports/sales/overview/?date_from=YYYY-MM-DD&date_to=YYYY-MM-DD
- GET /api/reports/sales/trends/?period=day|month
- GET /api/reports/sales/top-products/?limit=10
- GET /api/reports/inventory/summary/
- GET /api/reports/purchases/summary/
- GET /api/reports/exports/sales.xlsx?date_from=YYYY-MM-DD&date_to=YYYY-MM-DD
- GET /api/reports/exports/inventory.xlsx?date_from=YYYY-MM-DD&date_to=YYYY-MM-DD
- GET /api/reports/exports/purchases.xlsx?date_from=YYYY-MM-DD&date_to=YYYY-MM-DD

All endpoints require the relevant Auth Service permission claim. Projections are eventually consistent. Purchase order totals are projected by currency from submitted-order event snapshots; pre-migration events without financial snapshots contribute counts but not historical amounts.

Excel exports now run inside Reporting and read only its event-fact database. Sales exports include issued invoices and recorded payments, excluding invoices voided in the selected date range. Purchase exports include submitted orders and exclude orders with a cancellation event in the selected date range. The inventory workbook is explicitly an event-based movement ledger (stock in/out, adjustments, transfers, and physical counts), **not** a live on-hand balance or inventory valuation report. All exports are company-scoped, permission-checked, formula-injection-safe, and capped at 5,000 output rows.

Historical completeness depends on event retention/backfill: legacy records created before event publication will not appear until a controlled historical backfill is implemented and reconciled. The inventory projection remains movement-based; current balances and valuation are not represented.


## Historical event archive import

The Compose stack runs a dedicated `reporting-archive-worker` that drains `stockflow.events.archive` into the persistent `reporting-archive-data` volume using `archive_events`. Operational checks, snapshot/export steps, backup requirements, and retention limitations are documented in [`docs/REPORTING_ARCHIVE_OPERATIONS.md`](../../docs/REPORTING_ARCHIVE_OPERATIONS.md). The worker does not provide automatic rotation, off-host replication, or retention management; those remain production operations requirements.


The event publisher declares a durable `stockflow.events.archive` queue bound to the domain-event exchange. It captures events published after that binding is active; it does **not** reconstruct events from legacy tables or recover messages published before the queue existed. Export an approved, immutable snapshot of the queue as UTF-8 JSON Lines (one original event envelope per line, preserving `event_id`, `event_type`, `occurred_at` and `payload`). Do not synthesize timestamps or derive lifecycle events from current-state rows.

Import is intentionally dry-run by default:

```bash
python manage.py import_reporting_event_archive /path/to/events.jsonl
python manage.py import_reporting_event_archive /path/to/events.jsonl --commit
```

The importer accepts only `sales.*`, `purchases.*` and `inventory.*` events with a positive `payload.company_id` and timezone-aware ISO-8601 `occurred_at`. Other event families are counted and ignored. It preserves original UUIDs and timestamps, rejects malformed/conflicting records, and is idempotent for exact duplicate events. It inserts facts in bounded transactions; if a later batch fails, earlier batches remain committed and the same archive can safely be rerun. Use `--batch-size` (1-5000, default 500) to control transaction size.

This is an **additive import**, not a destructive projection reset. Back up Reporting before import, retain the source archive, inspect the dry-run counts, and rerun the read-only reconciliation/report checks after commit. A complete rebuild still requires a trustworthy archive covering the required history and an explicitly reviewed procedure for resetting/rebuilding the projection. A queue snapshot containing only post-extraction events is not proof of legacy historical completeness.
