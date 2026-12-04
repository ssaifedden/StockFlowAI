# StockFlowAI Catalog Service

Independent Django service owning product and category master data and its PostgreSQL database.

## API
- `GET/POST /api/catalog/categories/`
- `GET/PATCH/DELETE /api/catalog/categories/{id}/`
- `GET/POST /api/catalog/products/`
- `GET/PATCH/DELETE /api/catalog/products/{id}/`
- `GET /health/`

All business endpoints require an Auth Service token (`Authorization: Token <key>`) and the corresponding `VIEW_PRODUCTS` or `MANAGE_PRODUCTS` permission. Tenant scope is derived from the introspected principal, never from request input.

## Data ownership
Catalog stores `company_id` as a scalar tenant identifier and owns its category/product relations. It does not import Auth models or connect to the Auth database. Inventory, Sales and Purchases must consume Catalog contracts/events rather than querying this database.

## Migration
The existing monolith Catalog app remains the fallback until data is imported and dependent domains are switched to the service. Do not route production traffic here until the import/reconciliation and downstream compatibility work is complete.

## Import reconciliation

After importing, run the read-only exact comparison against the same read-only legacy connection:

```bash
docker compose -f infra/docker-compose.microservices.yml exec catalog-service python manage.py audit_legacy_catalog
```

The command compares source and target primary keys and every concrete model field for categories and products. Any missing, extra or changed row exits with an error. Keep the legacy route active until it passes.
