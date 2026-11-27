# StockFlowAI API Reference

Base path: `/api/`

## Authentication

The API uses DRF token authentication. Send the token on protected requests:

```http
Authorization: Token <token>
```

- `POST /api/auth/login/` — authenticate with `email` and `password`; returns a token and basic user data.
- `POST /api/auth/logout/` — revoke the current token.
- `GET /api/auth/protected/` — authentication smoke-test endpoint.
- `GET /api/auth/users/` — list users in the authenticated user's company; requires `MANAGE_USERS`.
- `POST /api/auth/users/create/` — create a user in the authenticated user's company; requires `MANAGE_USERS`.

## Catalog

Read operations require `VIEW_PRODUCTS`; create/update/delete operations require `MANAGE_PRODUCTS`.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| GET, POST | `/api/catalog/categories/` | List or create categories |
| GET, PUT, PATCH, DELETE | `/api/catalog/categories/{id}/` | Retrieve, update, or delete a category |
| GET, POST | `/api/catalog/products/` | List or create products |
| GET, PUT, PATCH, DELETE | `/api/catalog/products/{id}/` | Retrieve, update, or delete a product |

Catalog records are scoped to the authenticated user's company. Product creation requires a category belonging to the same company.

## Inventory

| Method | Endpoint | Permission | Purpose |
| --- | --- | --- | --- |
| GET, POST | `/api/inventory/warehouses/` | `VIEW_STOCK` / `MANAGE_WAREHOUSES` | List or create warehouses |
| GET, PUT, PATCH, DELETE | `/api/inventory/warehouses/{id}/` | `VIEW_STOCK` / `MANAGE_WAREHOUSES` | Retrieve, update, or deactivate a warehouse |
| GET | `/api/inventory/stock-balances/` | `VIEW_STOCK` | List stock balances; optional `warehouse_id` and `product_id` filters |
| GET | `/api/inventory/stock-movements/` | `VIEW_STOCK` | List movement history; optional `warehouse_id` and `product_id` filters |
| POST | `/api/inventory/stock-in/` | `MANAGE_STOCK` | Receive stock |
| POST | `/api/inventory/stock-out/` | `MANAGE_STOCK` | Issue stock |
| POST | `/api/inventory/stock-adjustment/` | `MANAGE_STOCK` | Set a corrected stock quantity |
| POST | `/api/inventory/stock-out-many/` | `MANAGE_STOCK` | Atomically issue multiple products using an idempotency key |

Warehouse deletion is a soft deactivation so historical movements remain available. Stock quantities use three decimal places.

## CRM

Customer reads require `VIEW_CUSTOMERS`; customer writes require `MANAGE_CUSTOMERS`. Supplier reads require `VIEW_SUPPLIERS`; supplier writes require `MANAGE_SUPPLIERS`.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| GET, POST | `/api/crm/customers/` | List or create customers |
| GET, PUT, PATCH, DELETE | `/api/crm/customers/{id}/` | Retrieve, update, or deactivate a customer |
| GET, POST | `/api/crm/suppliers/` | List or create suppliers |
| GET, PUT, PATCH, DELETE | `/api/crm/suppliers/{id}/` | Retrieve, update, or deactivate a supplier |

CRM list endpoints support search and pagination. Records are scoped to the authenticated user's company. DELETE deactivates rather than physically removes a record.

## Sales

Reads require `VIEW_SALES`; writes require `MANAGE_SALES`.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| GET, POST | `/api/sales/orders/` | List or create sales orders |
| GET, PUT, PATCH, DELETE | `/api/sales/orders/{id}/` | Retrieve or modify a draft order; DELETE is draft-only |
| POST | `/api/sales/orders/{id}/confirm/` | Confirm a draft order |
| POST | `/api/sales/orders/{id}/cancel/` | Cancel a draft or confirmed order |

Sales order creation requires at least one item. Customer and product references are checked against the order's company. Editing and deletion are draft-only. Confirm/cancel operations enforce explicit lifecycle transitions.

## Permission setup

Run `python manage.py sync_permission_codes` against the authentication database. The command synchronizes permission definitions only; it does not grant permissions to roles. Assign the required permission codes to the appropriate roles before calling protected endpoints.

## Current architecture note

The application is currently a Django modular monolith with separate PostgreSQL database aliases for authentication, catalog, inventory, CRM, and sales. Cross-database references are validated in application code; they are not database-enforced foreign keys or distributed transactions.

## Validation status

This reference documents the routes and behavior currently implemented on the `feat/auth-security-hardening` branch. The full multi-database test suite has not yet been executed against the project's real PostgreSQL environment. Verify the endpoints and payloads during integration testing before treating this reference as a final contract.
