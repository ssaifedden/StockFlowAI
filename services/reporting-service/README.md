# Reporting Service

The Reporting Service owns its PostgreSQL database and builds read models exclusively from RabbitMQ domain events. It does not query Sales, Inventory, Purchases, Catalog, CRM, or Auth databases.

## Run

Configure REPORTING_DB_*, DJANGO_SECRET_KEY, AUTH_SERVICE_URL, AUTH_SERVICE_SHARED_SECRET, RABBITMQ_URL, EVENT_QUEUE, EVENT_CONSUMER_NAME, EVENT_ROUTING_KEYS, and EVENT_HANDLER. Run migrations, start Gunicorn, and run `python manage.py consume_events` as a separate worker.

## API

- GET /api/reports/dashboard/
- GET /api/reports/sales/overview/?date_from=YYYY-MM-DD&date_to=YYYY-MM-DD
- GET /api/reports/sales/trends/?period=day|month
- GET /api/reports/sales/top-products/?limit=10
- GET /api/reports/inventory/summary/
- GET /api/reports/purchases/summary/

All endpoints require the relevant Auth Service permission claim. Projections are eventually consistent. Current inventory output is movement-based, not a live balance or valuation; purchase totals by currency are not yet projected. Excel exports remain in the legacy monolith until their output is moved to this service.
