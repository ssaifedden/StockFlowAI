# Frontend API integration map

This map was checked against the Django URL configuration and domain URL modules on `feat/frontend-foundation`. It records route paths, not a guarantee that every request is authorized for every role. Django remains authoritative for company scoping and permissions.

## Shared rules

- API prefix: `/api`.
- Authentication: DRF token header `Authorization: Token <token>`.
- The frontend API client adds the token and handles unauthorized responses.
- Do not trust client-side role/company values to authorize operations.
- Generic API service wrappers live in `frontend/src/lib/erpApi.ts`. Response types are caller-supplied generics until the matching serializer contract is modeled and validated.
- List endpoints may have different pagination envelopes. Do not assume every list returns a bare array.


## Authentication and user administration — `/api/auth/`

| Method | Endpoint | Operation |
|---|---|---|
| POST | `login/` | Authenticate and issue a DRF token |
| POST | `logout/` | Revoke the current token |
| GET | `users/` | List users in the authenticated user's company, including their primary role |
| POST | `users/create/` | Create a company-scoped user and assign one primary role |
| PATCH | `users/{id}/` | Update a user's name, active status, or primary role |

User administration requires `MANAGE_USERS`. Only an ADMIN may assign ADMIN/MANAGER roles or change the role/status of an existing ADMIN/MANAGER. Users cannot deactivate themselves or change their own role. Deactivation revokes existing DRF tokens. The user update endpoint scopes target lookups to the caller's company and returns 404 for users outside that company.

## Catalog — `/api/catalog/`

| Method | Endpoint | Operation |
|---|---|---|
| GET, POST | `categories/` | List / create category |
| GET, PUT/PATCH, DELETE | `categories/{id}/` | Retrieve / update / deactivate-or-delete category |
| GET, POST | `products/` | List / create product |
| GET, PUT/PATCH, DELETE | `products/{id}/` | Retrieve / update / deactivate product |

Both list/create endpoints use `VIEW_PRODUCTS` for reads and `MANAGE_PRODUCTS` for writes. Product delete is a soft deactivation in the backend. Category deletion can return HTTP 409 when products still reference it.

## Inventory — `/api/inventory/`

| Method | Endpoint | Operation |
|---|---|---|
| GET, POST | `warehouses/` | List / create warehouse |
| GET, PUT/PATCH, DELETE | `warehouses/{id}/` | Retrieve / update / deactivate warehouse |
| GET | `stock-balances/` | Stock balances; supports `warehouse_id`, `product_id` |
| GET | `stock-movements/` | Movement history; supports `warehouse_id`, `product_id`, `date_from`, `date_to` |
| GET | `low-stock/` | Low-stock balances; supports `warehouse_id` |
| POST | `stock-in/` | Receive stock |
| POST | `stock-out/` | Issue stock |
| POST | `stock-adjustment/` | Adjust stock |
| POST | `stock-out-many/` | Multi-line stock issue |
| GET, POST | `transfers/` | List / create stock transfer |
| GET, POST | `stock-counts/` | List / create stock count |

Warehouse reads require `VIEW_STOCK`; warehouse writes require `MANAGE_WAREHOUSES`. Balance/movement reads require `VIEW_STOCK`; stock mutations require `MANAGE_STOCK`. Transfer/count creation uses idempotency keys; retain and reuse the same key for a retry of the same user intent, never for a different payload.

## CRM — `/api/crm/`

| Method | Endpoint | Operation |
|---|---|---|
| GET, POST | `customers/` | List / create customer |
| GET, PUT/PATCH, DELETE | `customers/{id}/` | Retrieve / update / deactivate customer |
| GET, POST | `suppliers/` | List / create supplier |
| GET, PUT/PATCH, DELETE | `suppliers/{id}/` | Retrieve / update / deactivate supplier |

Customer endpoints use `VIEW_CUSTOMERS` / `MANAGE_CUSTOMERS`; supplier endpoints use `VIEW_SUPPLIERS` / `MANAGE_SUPPLIERS`. List endpoints support search by name, email, and phone and use the CRM pagination class.

## Sales — `/api/sales/`

| Method | Endpoint | Operation |
|---|---|---|
| GET, POST | `orders/` | List / create sales order |
| GET, PUT/PATCH, DELETE | `orders/{id}/` | Retrieve / update / delete draft order only |
| POST | `orders/{id}/confirm/` | Confirm order |
| POST | `orders/{id}/cancel/` | Cancel order |
| POST | `orders/{id}/invoice/` | Create invoice from order |
| GET | `invoices/` | List invoices |
| POST | `invoices/{id}/payments/` | Record invoice payment |
| POST | `invoices/{id}/void/` | Void invoice |
| GET | `invoices/{id}/pdf/` | Download invoice PDF |

Sales order deletion is allowed only while the order is a draft. Confirmation, cancellation, payment, and void operations are consequential business actions. UI must show a review/confirmation step and surface permission/validation errors; backend authorization is still mandatory. PDF responses are binary.

## Purchases — `/api/purchases/`

| Method | Endpoint | Operation |
|---|---|---|
| GET, POST | `orders/` | List / create purchase order |
| GET, PUT/PATCH, DELETE | `orders/{id}/` | Retrieve / update / delete draft purchase order only |
| POST | `orders/{id}/submit/` | Submit order |
| POST | `orders/{id}/approve/` | Approve order |
| POST | `orders/{id}/cancel/` | Cancel order |
| POST | `orders/{id}/receive/` | Receive goods |
| POST | `orders/{id}/returns/` | Create supplier return |
| POST | `orders/{id}/returns/{return_id}/approve/` | Approve supplier return |
| POST | `orders/{id}/returns/{return_id}/cancel/` | Cancel pending supplier return |

Purchase order deletion is allowed only while the order is a draft. Approval, receiving, cancellation, and supplier-return actions must have explicit confirmation in the UI and must respect backend permissions and workflow states.

## Reports — `/api/reports/`

| Method | Endpoint | Operation |
|---|---|---|
| GET | `dashboard/` | Combined dashboard metrics |
| GET | `sales/overview/` | Sales totals |
| GET | `sales/trends/` | Sales trend; `period=day|month` |
| GET | `sales/top-products/` | Top-selling products; `limit` from 1 to 50 |
| GET | `inventory/summary/` | Inventory summary |
| GET | `purchases/summary/` | Purchase summary |
| GET | `exports/sales.xlsx` | Sales workbook |
| GET | `exports/inventory.xlsx` | Inventory workbook |
| GET | `exports/purchases.xlsx` | Purchases workbook |

Report date filters use `date_from` and `date_to` in `YYYY-MM-DD` format where applicable. The dashboard endpoint requires all report permissions, so a user with partial report access may receive a denial; use the individual report endpoints when building permission-aware sections.

## Not yet covered by the first frontend service module

Authentication and health-check endpoints remain in their existing dedicated modules/routes. Audit endpoints are intentionally not exposed in the first ERP service wrapper until their read permissions and response contract are reviewed.

## Validation still required

- Confirm exact serializer request/response shapes before adding domain forms and concrete TypeScript interfaces.
- Confirm pagination envelope for each list endpoint.
- Verify permission behavior with representative roles and two companies.
- Run frontend typecheck/build and integration tests against a running local Django instance.
