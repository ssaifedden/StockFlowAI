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
