# Microservices local infrastructure

The migration harness currently runs twenty-three containers:
- `auth-db` and `auth-service`: independently owned identity database and Auth API.
- `catalog-db` and `catalog-service`: independently owned product/category database and Catalog API.
- `crm-db` and `crm-service`: independent customer/supplier database and CRM API.
- `inventory-db` and `inventory-service`: isolated stock ledger, warehouses, movements, transfers and count API.
- `sales-db` and `sales-service`: isolated sales orders, invoices, payments and stock orchestration API.
- `purchases-db` and `purchases-service`: isolated purchase orders, goods receipts and supplier returns.
- `reporting-db` and `reporting-service`: isolated event-fed read models and reporting API; the service consumes only broker events, not domain databases.
- `rabbitmq`: durable topic exchange for domain events.
- `sales-outbox-worker`, `purchases-outbox-worker`, `inventory-outbox-worker`: publish committed transactional outbox records with persistent delivery and publisher confirms.
- `sales-saga-reconciler`: resumes durable Sales confirmation/cancellation Sagas using bounded exponential retries and Inventory idempotency keys.
- `reporting-event-consumer`: idempotently consumes Sales, Purchases and Inventory events into the Reporting database inbox and read model.
- `reporting-archive-worker`: drains the durable all-events archive queue to an append-only JSONL file on the persistent `reporting-archive-data` volume; it acknowledges a broker message only after the file has been flushed and fsynced. Malformed envelopes are retained separately in `events.jsonl.invalid.jsonl` for repair.
- `api-gateway`: public API entry point.

Set `RABBITMQ_PASSWORD` to a strong URL-safe secret. Sales, Purchases and Inventory persist domain events in their own database outboxes; dedicated workers publish them to the durable `stockflow.events` topic exchange. The Reporting Service now consumes domain events into an Inbox and an event-fact read model. Projections are eventually consistent and currently partial: inventory reports movement totals rather than current stock valuation. Purchase order financial snapshots are projected by currency; historical events created before those snapshots may contribute counts but not complete financial totals. The eventing layer includes bounded outbox retry/backoff, dead-letter handling and manual replay; Reporting consumers use durable retry/DLQ handling. Sales confirmation/cancellation now use persisted SagaExecution/SagaStep records, lease-based execution, bounded exponential retries and idempotent Inventory compensation for cancellation. Purchases goods-receipt and supplier-return workflows now use durable SagaExecution/SagaStep records, stable Inventory idempotency keys, pending states, bounded exponential retries and a dedicated reconciler worker. These mechanisms require deployment-level failure testing and operator runbooks.

The gateway routes `/api/auth/*` to Auth Service and `/api/catalog/*` to Catalog Service and `/api/crm/*` to CRM Service and `/api/inventory/*` to Inventory Service and `/api/sales/*` to Sales Service and `/api/purchases/*` to Purchases Service and `/api/reports/*` to Reporting Service. All remaining `/api/*` routes still forward to the legacy Django monolith on the host at port 8000. This is a deliberate strangler migration. Sales, Purchases and Inventory Excel exports have been extracted into Reporting Service and read only its event-fact projection. AI remains in the monolith: the repository currently contains AI architecture/roadmap documentation, not a runnable AI feature or AI microservice.

## Start

From repository root, set unique high-entropy values:
- `AUTH_DB_PASSWORD`
- `AUTH_DJANGO_SECRET_KEY`
- `AUTH_SERVICE_SHARED_SECRET`
- `CATALOG_DB_PASSWORD`
- `CATALOG_DJANGO_SECRET_KEY`
- `CRM_DB_PASSWORD` and `CRM_DJANGO_SECRET_KEY`
- `INVENTORY_DB_PASSWORD` and `INVENTORY_DJANGO_SECRET_KEY`
- `SALES_DB_PASSWORD` and `SALES_DJANGO_SECRET_KEY`
- `PURCHASES_DB_PASSWORD` and `PURCHASES_DJANGO_SECRET_KEY`
- `REPORTING_DB_PASSWORD` and `REPORTING_DJANGO_SECRET_KEY`
- `RABBITMQ_PASSWORD`

First, prepare the root `.env` file in PowerShell (safe to run more than once):

```powershell
powershell -ExecutionPolicy Bypass -File .\\scripts\\prepare-microservices-env.ps1
```

This copies `.env.example` only when `.env` is absent. If `.env` already exists, it preserves existing values and adds only missing or blank Documents Service variables. The script then validates the Compose configuration. Keep `.env` local and never commit it.

After the validation succeeds, start the stack:

```powershell
docker compose -f infra/docker-compose.microservices.yml up -d --build
```

Gateway: `http://localhost:8080`. Auth Service is host-bound to `127.0.0.1:8001` for the legacy monolith's internal introspection call. The legacy monolith must remain running on host port 8000 for routes not yet extracted.

Set the root monolith environment:
```dotenv
AUTH_SERVICE_URL=http://localhost:8001
AUTH_SERVICE_SHARED_SECRET=<same shared secret used by Auth Service>
```

Set frontend `VITE_API_BASE_URL=/api` when the frontend is served behind the gateway, or `http://localhost:8080/api` when hosted separately.

## Import existing data

### Auth
Configure `LEGACY_AUTH_DB_NAME/USER/PASSWORD/HOST/PORT` in Compose using a read-only account. Preview and then explicitly run:
```bash
docker compose -f infra/docker-compose.microservices.yml exec auth-service python manage.py import_legacy_auth_data --dry-run
docker compose -f infra/docker-compose.microservices.yml exec auth-service python manage.py import_legacy_auth_data
```
This preserves user IDs/password hashes and RBAC relationships; active tokens are not copied.

### CRM
Configure `LEGACY_CRM_DB_NAME/USER/PASSWORD/HOST/PORT` using a read-only account. Preview and import explicitly:
\`\`\`bash
docker compose -f infra/docker-compose.microservices.yml exec crm-service python manage.py import_legacy_crm --dry-run
docker compose -f infra/docker-compose.microservices.yml exec crm-service python manage.py import_legacy_crm
\`\`\`

### Inventory
Configure `LEGACY_INVENTORY_DB_NAME/USER/PASSWORD/HOST/PORT` using a read-only account. Preview and import explicitly:
\`\`\`bash
docker compose -f infra/docker-compose.microservices.yml exec inventory-service python manage.py import_legacy_inventory --dry-run
docker compose -f infra/docker-compose.microservices.yml exec inventory-service python manage.py import_legacy_inventory
\`\`\`
The importer copies warehouses, balances, operations, movements, transfers and stock counts while preserving IDs. Catalog validation is a private service-to-service endpoint and is blocked by the public gateway.

### Purchases
Configure `LEGACY_PURCHASES_DB_NAME/USER/PASSWORD/HOST/PORT` with a read-only account. Preview and explicitly import:
```bash
docker compose -f infra/docker-compose.microservices.yml exec purchases-service python manage.py import_legacy_purchases --dry-run
docker compose -f infra/docker-compose.microservices.yml exec purchases-service python manage.py import_legacy_purchases
```
Purchases uses protected Catalog/CRM snapshots and private Inventory stock-in/stock-out operations. Goods receipts and supplier-return approvals persist durable Sagas before calling Inventory; the Purchases Saga reconciler resumes retries and lease-expired executions. Do not cut over until imports, cross-service reconciliation and failure recovery are verified.

### Sales
Configure `LEGACY_SALES_DB_NAME/USER/PASSWORD/HOST/PORT` with a read-only account. Preview and explicitly import:
```bash
docker compose -f infra/docker-compose.microservices.yml exec sales-service python manage.py import_legacy_sales --dry-run
docker compose -f infra/docker-compose.microservices.yml exec sales-service python manage.py import_legacy_sales
```
The importer preserves sales order, line, invoice, invoice line, invoice sequence and payment IDs. Sales uses private internal contracts with Catalog, CRM and Inventory; those paths are blocked at the public gateway.

### Catalog
Configure `LEGACY_CATALOG_DB_NAME/USER/PASSWORD/HOST/PORT` using a read-only account. Preview and then explicitly run:
```bash
docker compose -f infra/docker-compose.microservices.yml exec catalog-service python manage.py import_legacy_catalog --dry-run
docker compose -f infra/docker-compose.microservices.yml exec catalog-service python manage.py import_legacy_catalog
```
The importer preserves category/product IDs, SKU values and product/category relationships. It uses upsert-by-primary-key; back up both databases and review counts before the real import.

Do not switch real traffic to either extracted service until import/reconciliation, downstream compatibility, and verification are complete. In particular, Sales and Purchases are extracted but must not be switched until imports and cross-service stock workflows are reconciled and verified.

## Reporting and migration limitations\n\n- Reporting consumes new domain events and maintains local event-fact projections. A verified historical backfill/rebuild from trustworthy historical event data has not been completed. Current-state legacy rows alone cannot reconstruct the exact historical sequence of invoices, payments, stock movements, or purchase lifecycle transitions; do not fabricate event timestamps or historical financial facts.\n- The inventory report/export is movement-based. It is not a live stock-balance, cost valuation, or accounting valuation report.\n- Frontend wrappers now target the extracted service routes, but browser-level end-to-end verification against the full stack remains a release gate.\n- The six legacy data importers and row-level reconciliation commands must be run against real, backed-up source data. Cross-service scalar ID integrity must also pass before cutover.\n- Keep the `/api/` legacy fallback until all remaining routes have been mapped and moved, imported data is reconciled, and frontend/domain workflows pass end-to-end tests.\n\nThis is a development migration harness, not a production topology. No service is allowed to query or write another service's database.


### Event archive operations

The Outbox publisher binds a durable `stockflow.events.archive` queue to capture all events after the binding is created. The `reporting-archive-worker` persists each valid envelope to `/var/lib/stockflow/archive/events.jsonl` on a named persistent volume and acknowledges it only after fsync; malformed envelopes are written to a sibling `.invalid.jsonl` file and acknowledged only after that write is durable. The worker is single-writer by design. Back up this volume to external immutable storage, monitor free disk space and queue depth, and establish rotation/retention before production. Do not delete the RabbitMQ queue or archive volume until an external backup has been verified. Import historical JSONL into Reporting with `import_reporting_event_archive <path> --commit` only after a successful dry run; import is additive and idempotent, and does not fabricate missing legacy events.
