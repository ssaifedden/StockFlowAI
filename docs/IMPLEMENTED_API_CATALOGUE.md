# StockFlowAI — Implemented API Catalogue

This catalogue is aligned with the URL configuration at commit `ec50d75f1de7d50d0ed31e5656a3c06d0c0e6bd9`. It describes registered routes, not a substitute for request/response schemas. The interactive OpenAPI document is available at `/api/schema/` and Swagger UI at `/api/docs/`.

## Authentication

Protected endpoints use DRF token authentication:

```http
Authorization: Token <token>
```

- `POST /api/auth/login/` — authenticate with email and password; returns the access token.
- `POST /api/auth/logout/` — revoke the current token.
- `GET /api/auth/protected/` — authenticated-user smoke test.
- `GET /api/auth/users/` — list company users (`MANAGE_USERS`).
- `POST /api/auth/users/create/` — create a company user (`MANAGE_USERS`).

The `products-test/` and `manage-products-test/` routes are permission-test endpoints, not business CRUD APIs.

## Catalogue

| Methods | Endpoint | Purpose |
|---|---|---|
| GET, POST | `/api/catalog/categories/` | List/create categories |
| GET, PUT, PATCH, DELETE | `/api/catalog/categories/{id}/` | Category detail/update/deactivation |
| GET, POST | `/api/catalog/products/` | List/create products |
| GET, PUT, PATCH, DELETE | `/api/catalog/products/{id}/` | Product detail/update/deactivation |

Reads use `VIEW_PRODUCTS`; mutations use `MANAGE_PRODUCTS`. Catalogue querysets are company-scoped. Product deletion is a soft deactivation to preserve historical references.

## Inventory

| Methods | Endpoint | Purpose |
|---|---|---|
| GET, POST | `/api/inventory/warehouses/` | List/create warehouses |
| GET, PUT, PATCH, DELETE | `/api/inventory/warehouses/{id}/` | Retrieve/update/deactivate warehouse |
| GET | `/api/inventory/stock-balances/` | Stock balances; filters: `warehouse_id`, `product_id` |
| GET | `/api/inventory/stock-movements/` | Movement history; filters: `warehouse_id`, `product_id`, `date_from`, `date_to` |
| POST | `/api/inventory/stock-in/` | Receive stock |
| POST | `/api/inventory/stock-out/` | Issue stock |
| POST | `/api/inventory/stock-adjustment/` | Record stock adjustment |
| POST | `/api/inventory/stock-out-many/` | Multi-item stock issue with idempotency |
| GET, POST | `/api/inventory/transfers/` | List/create warehouse transfers |
| GET | `/api/inventory/low-stock/` | List stock at/below configured minimum |
| GET, POST | `/api/inventory/stock-counts/` | List/create stock counts |

Stock reads require `VIEW_STOCK`; stock mutations require `MANAGE_STOCK`; warehouse management uses `MANAGE_WAREHOUSES`. Inventory operations validate product ownership against Catalogue and warehouse ownership against the authenticated company.

## CRM

| Methods | Endpoint | Purpose |
|---|---|---|
| GET, POST | `/api/crm/customers/` | List/create customers |
| GET, PUT, PATCH, DELETE | `/api/crm/customers/{id}/` | Customer detail/update/deactivation |
| GET, POST | `/api/crm/suppliers/` | List/create suppliers |
| GET, PUT, PATCH, DELETE | `/api/crm/suppliers/{id}/` | Supplier detail/update/deactivation |

Customer endpoints use `VIEW_CUSTOMERS` / `MANAGE_CUSTOMERS`; supplier endpoints use `VIEW_SUPPLIERS` / `MANAGE_SUPPLIERS`. Records are company-scoped; deletion is a soft deactivation.

## Sales and invoicing

| Methods | Endpoint | Purpose |
|---|---|---|
| GET, POST | `/api/sales/orders/` | List/create sales orders |
| GET, PUT, PATCH, DELETE | `/api/sales/orders/{id}/` | Retrieve/update/delete draft order |
| POST | `/api/sales/orders/{id}/confirm/` | Confirm order and coordinate stock deduction |
| POST | `/api/sales/orders/{id}/cancel/` | Cancel order and coordinate stock restoration |
| GET | `/api/sales/invoices/` | List invoices |
| POST | `/api/sales/orders/{id}/invoice/` | Create invoice from order |
| GET | `/api/sales/invoices/{id}/pdf/` | Download invoice PDF |
| POST | `/api/sales/invoices/{id}/payments/` | Record invoice payment |
| POST | `/api/sales/invoices/{id}/void/` | Void invoice with audit reason |

Sales order reads use `VIEW_SALES`; order writes use `MANAGE_SALES`. Invoice endpoints have their own invoice permission codes. Orders and invoices are tenant-scoped. Confirm/cancel workflows coordinate separate Sales and Inventory databases and therefore use retryable/idempotent safeguards rather than a distributed database transaction.

## Procurement

| Methods | Endpoint | Purpose |
|---|---|---|
| GET, POST | `/api/purchases/orders/` | List/create purchase orders |
| GET, PUT, PATCH, DELETE | `/api/purchases/orders/{id}/` | Retrieve/update/delete eligible draft order |
| POST | `/api/purchases/orders/{id}/submit/` | Submit order |
| POST | `/api/purchases/orders/{id}/approve/` | Approve order |
| POST | `/api/purchases/orders/{id}/cancel/` | Cancel order |
| POST | `/api/purchases/orders/{id}/receive/` | Record goods receipt |
| POST | `/api/purchases/orders/{id}/returns/` | Create supplier return |
| POST | `/api/purchases/orders/{id}/returns/{return_id}/approve/` | Approve supplier return |
| POST | `/api/purchases/orders/{id}/returns/{return_id}/cancel/` | Cancel supplier return |

Purchase reads use `VIEW_PURCHASES`; order writes use `MANAGE_PURCHASES`; approval actions use `APPROVE_PURCHASES`. Goods receipts and supplier returns coordinate with Inventory using explicit workflow and idempotency rules.

## Reports and exports

| Methods | Endpoint | Purpose |
|---|---|---|
| GET | `/api/reports/dashboard/` | Combined dashboard summary |
| GET | `/api/reports/sales/overview/` | Invoice/sales totals |
| GET | `/api/reports/sales/trends/` | Daily/monthly sales trends |
| GET | `/api/reports/sales/top-products/` | Top-selling invoice products |
| GET | `/api/reports/inventory/summary/` | Inventory summary |
| GET | `/api/reports/purchases/summary/` | Procurement summary |
| GET | `/api/reports/exports/sales.xlsx` | Sales Excel export |
| GET | `/api/reports/exports/inventory.xlsx` | Inventory Excel export |
| GET | `/api/reports/exports/purchases.xlsx` | Purchases Excel export |

Date-based reports accept `date_from` and `date_to` in `YYYY-MM-DD` format where applicable. Sales reporting requires invoice-view permission, inventory reporting requires stock-view permission, and purchase reporting requires purchase-view permission. The combined dashboard requires all report permissions.

## Audit and operational health

- `GET /api/audit/events/` — company-scoped audit event history; requires the configured audit-view permission.
- `GET /api/health/live/` — process liveness check.
- `GET /api/health/ready/` — dependency/readiness check; may return unavailable when a required database is unhealthy.

## Permission provisioning

Run `python manage.py sync_permission_codes` against the authentication database after migrations. This synchronizes permission definitions; it does not grant permissions to roles. Assign the intended codes to roles in the auth database before testing protected operations.

## Architecture and consistency boundary

StockFlowAI is currently a Django modular monolith with domain-specific PostgreSQL database aliases. It is not yet a collection of independently deployable microservices. Cross-database IDs are validated in application code; Django cannot provide one atomic transaction across the separate databases. Critical workflows therefore require idempotency, retry/reconciliation, and integration tests.

## Verification note

A route being registered does not by itself prove its runtime behavior. Validate permissions, tenant isolation, payload schemas, error responses, and cross-database failure recovery with the project's PostgreSQL test environment. Use the generated OpenAPI schema as the machine-readable contract.
