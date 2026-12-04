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

All endpoints require the relevant Auth Service permission claim. Projections are eventually consistent. Inventory reporting consumes bulk and individual stock-in/stock-out events, stock adjustments, warehouse transfers and physical stock-count snapshots; it exposes transfer volume and net count variance but remains movement-based, not a live balance or valuation; purchase order totals are projected by currency from submitted-order event snapshots; pre-migration events without financial snapshots contribute counts but not historical amounts. Excel exports remain in the legacy monolith until their output is moved to this service.
