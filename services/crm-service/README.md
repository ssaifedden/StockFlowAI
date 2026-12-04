# StockFlowAI CRM Service

Independent Django service owning customers and suppliers in its own PostgreSQL database.

## API
- `/api/crm/customers/` and `/api/crm/customers/{id}/`
- `/api/crm/suppliers/` and `/api/crm/suppliers/{id}/`
- `/health/`

All business endpoints require an Auth Service token and enforce VIEW/MANAGE customer or supplier permission claims. Tenant scope is derived from the authenticated principal. Customer credit limits are non-negative; supplier lead time is non-negative; deletes are soft deactivations.

The service does not import Auth models or connect to Auth DB. Sales/Purchases must call CRM APIs or consume CRM events; do not query this database directly. Import and gateway routing remain pending in this increment.
