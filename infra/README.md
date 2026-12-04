# Microservices local infrastructure

The migration harness currently runs eight containers:
- `auth-db` and `auth-service`: independently owned identity database and Auth API.
- `catalog-db` and `catalog-service`: independently owned product/category database and Catalog API.
- `crm-db` and `crm-service`: independent customer/supplier database and CRM API.
- `inventory-db` and `inventory-service`: isolated stock ledger, warehouses, movements, transfers and count API.
- `api-gateway`: public API entry point.

The gateway routes `/api/auth/*` to Auth Service and `/api/catalog/*` to Catalog Service and `/api/crm/*` to CRM Service and `/api/inventory/*` to Inventory Service. All remaining `/api/*` routes still forward to the legacy Django monolith on the host at port 8000. This is a deliberate strangler migration; CRM, Inventory, Sales, Purchases, Reporting and AI are not extracted yet.

## Start

From repository root, set unique high-entropy values:
- `AUTH_DB_PASSWORD`
- `AUTH_DJANGO_SECRET_KEY`
- `AUTH_SERVICE_SHARED_SECRET`
- `CATALOG_DB_PASSWORD`
- `CATALOG_DJANGO_SECRET_KEY`

Then run:

```bash
docker compose -f infra/docker-compose.microservices.yml up --build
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

### Catalog
Configure `LEGACY_CATALOG_DB_NAME/USER/PASSWORD/HOST/PORT` using a read-only account. Preview and then explicitly run:
```bash
docker compose -f infra/docker-compose.microservices.yml exec catalog-service python manage.py import_legacy_catalog --dry-run
docker compose -f infra/docker-compose.microservices.yml exec catalog-service python manage.py import_legacy_catalog
```
The importer preserves category/product IDs, SKU values and product/category relationships. It uses upsert-by-primary-key; back up both databases and review counts before the real import.

Do not switch real traffic to either extracted service until import/reconciliation, downstream compatibility, and verification are complete. In particular, legacy Inventory/Sales/Purchases still rely on Catalog IDs and database-level assumptions; convert those dependencies to service APIs/events before full Catalog cutover.

This is a development migration harness, not a production topology. No service is allowed to query or write another service's database.
