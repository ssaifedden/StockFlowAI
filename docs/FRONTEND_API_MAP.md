# Frontend API integration map

This map is maintained against the extracted service URL configurations on `feat/microservices-migration-foundation`. It records route paths, not a guarantee that every request is authorized for every role. Django remains authoritative for company scoping and permissions.

## Shared rules

- API prefix: `/api`.
- Authentication: DRF token header `Authorization: Token <token>`.
- The frontend API client adds the token and handles unauthorized responses.
- Do not trust client-side role/company values to authorize operations.
- Generic API service wrappers live in `frontend/src/lib/erpApi.ts`. Response types are caller-supplied generics until the matching serializer contract is modeled and validated.
- List endpoints may have different pagination envelopes. Do not assume every list returns a bare array.

## Authentication — `/api/auth/`

| Method | Endpoint | Operation |
|---|---|---|
| POST | `login/` | Authenticate and issue a token |
| GET | `me/` | Validate token and retrieve current identity |
| POST | `logout/` | Revoke current token |

The frontend validates persisted sessions through `GET /api/auth/me/`. Do not use the legacy `/api/auth/protected/` route.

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

## Document Center — `/api/documents/`

| Method | Endpoint | Operation |
|---|---|---|
| GET, POST | `/` | List company-scoped documents / upload a document |
| GET | `/{document_id}/` | Retrieve document metadata |
| GET | `/{document_id}/download/` | Download the private original file |
| POST | `/{document_id}/archive/` | Archive a document |
| POST | `/{document_id}/process/` | Queue a mock/provider-neutral extraction attempt |
| GET | `/{document_id}/extractions/latest/` | Retrieve latest extraction and proposed fields |
| POST | `/{document_id}/extractions/{extraction_id}/fields/{field_id}/review/` | Accept, correct, or reject one extracted field |

Reads require `VIEW_DOCUMENTS`; upload, archive, process, and field review require `MANAGE_DOCUMENTS`. Original files are stored in a private volume and are not served from a public media URL. Extraction is a foundation/mock provider only: it does not create purchase orders, inventory movements, invoices, or other business records.

## Not yet covered by the first frontend service module

Authentication and health-check endpoints remain in their existing dedicated modules/routes. Audit endpoints are intentionally not exposed in the first ERP service wrapper until their read permissions and response contract are reviewed.

## Validation still required

- Confirm exact serializer request/response shapes before adding domain forms and concrete TypeScript interfaces.
- Confirm pagination envelope for each list endpoint.
- Verify permission behavior with representative roles and two companies.
- Run frontend typecheck/build and integration tests against a running local Django instance.


### Document Center to Purchases

- `POST /api/purchases/supplier-invoice-drafts/from-document/` creates a tenant-scoped supplier invoice draft from human-reviewed fields. Purchases validates the active supplier in CRM and verifies the source document with Document Service using an internal shared-secret endpoint. Only `VERIFIED` supplier invoices are accepted; duplicates return HTTP 409. The endpoint creates a draft header only and has no payment, accounting, or inventory side effects.


## Product VAT and Sales tax calculation

- Catalog products expose a configurable `tax_rate` percentage (0–100; default 20.00) through the existing product create/update/list APIs.
- Sales order line VAT rates are sourced from the tenant-scoped Catalog product record; clients cannot override the stored rate on a line.
- Sales orders persist line-level `tax_rate` and `tax_amount`, plus order-level `tax_total`. Order totals are calculated server-side as net HT after discount plus VAT.
- Order-level discounts are allocated proportionally across line bases before VAT is calculated.
- Issued invoice lines copy the order VAT snapshot, so later product rate changes do not rewrite issued invoices.
- The invoice PDF shows per-line VAT rate and amount alongside HT amounts.
- VAT rates are configurable percentages, not a legal-rate catalogue; companies must select the rate applicable to each product under current tax rules.


## Purchase Order VAT

- Purchase order creation resolves each product from the tenant-scoped Catalog service and snapshots its configured `tax_rate` onto the purchase line. Client-supplied VAT rates are not trusted.
- Purchase lines expose read-only `tax_rate` and `tax_amount`; the purchase order exposes read-only `tax_total` and TTC `total`.
- Order discount is allocated proportionally across line HT bases before VAT is calculated. Each line VAT amount is rounded to two decimals using half-up rounding; order VAT is the sum of rounded line VAT amounts.
- Product rate changes do not rewrite existing purchase-order line tax snapshots.
- Supplier invoice draft extraction remains header-only; OCR line-item matching and supplier-bill posting are not included in this milestone.
