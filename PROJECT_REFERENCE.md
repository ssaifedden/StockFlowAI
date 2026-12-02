# StockFlowAI — Project Reference

> Living project reference. Update this document whenever a feature is completed, tested, redesigned, or added.
> Last updated: 2026-12-02

## 1. Project vision

StockFlowAI is a web-based business management platform for small and medium-sized businesses. Its core purpose is to centralize day-to-day commercial operations in one system:

- Manage companies, users, roles, and permissions.
- Maintain a product catalogue and product categories.
- Track warehouse stock, stock balances, and stock movements.
- Manage customers and customer-related information.
- Create and manage sales orders, calculate totals, and coordinate sales with inventory.
- Manage supplier purchase orders, approval, and planned goods receipts.
- Provide a foundation for future invoicing, reporting, and business analytics.

The intended result is a secure, multi-company application in which each company can manage its own data and authorized users can perform only the operations allowed by their roles.

## 2. Main technical direction

- Backend: Python, Django, Django REST Framework.
- Database: PostgreSQL.
- Data access: Django ORM with multiple database aliases.
- API style: REST endpoints.
- Authentication and authorization: custom user/account model, company context, role-based permissions.
- Frontend: planned as a separate implementation phase; the backend/API is being completed first.

### Current database aliases

The project has used these Django database aliases:

| Alias | Responsibility |
|---|---|
| `default` | Core/default Django data and account-related data, according to router configuration |
| `catalog` | Product catalogue and categories |
| `inventory` | Warehouses, stock balances, stock movements, stock operations |
| `crm` | Customer records |
| `sales` | Sales orders and order items |
| `purchases` | Purchase orders and purchase order items |

The domains are separated across databases. Cross-database references are represented by scalar IDs (for example, `product_id`, `customer_id`, `supplier_id`, and `company_id`) rather than ordinary cross-database foreign keys. Services must validate those references against the owning database.

## 3. Main business domains

### Accounts and security
- Company-aware users.
- Roles and permissions, including roles such as ADMIN, MANAGER, and EMPLOYEE.
- API access must be scoped to the authenticated user's company.
- Permission names already used in the Sales API include `VIEW_SALES` and `MANAGE_SALES`.

### Catalogue
- Product and category management.
- Products belong to a company and category.
- Product records include fields such as name, SKU, purchase price, selling price, and active state.
- Product IDs are referenced by Inventory and Sales.

### Inventory
- Warehouses are company-scoped and can be marked as the default warehouse.
- Stock balances are tracked by company, warehouse, and product.
- Stock movements preserve the history of stock-in, stock-out, and adjustment operations.
- Service functions include `stock_in`, `stock_out`, `stock_adjustment`, `stock_out_many`, and the recently added `stock_in_many`.
- Product ownership/active-state validation is performed against the `catalog` database.
- Multi-item stock operations use idempotency keys to avoid applying the same logical operation more than once.

### CRM
- Customer and supplier records are company-scoped.
- Sales validates customer references against the CRM database.
- Procurement validates supplier references against the CRM database.

### Procurement (initial foundation)
- Dedicated `purchases` database alias and Django app.
- Purchase orders preserve supplier, product/SKU snapshots, quantities, unit costs, totals, expected delivery date, and approval metadata.
- Lifecycle: `DRAFT`, `SUBMITTED`, `APPROVED`, `PARTIALLY_RECEIVED`, `RECEIVED`, `CANCELLED`.
- API supports company-scoped create/list/detail/update/delete for drafts, submit, and approve.
- Supplier and product references are validated against CRM and Catalogue, including company ownership and active status.
- Creating or approving an order does not change stock. Goods receipt and idempotent Inventory stock-in are the next stage.
- Permission codes: `VIEW_PURCHASES`, `MANAGE_PURCHASES`, `APPROVE_PURCHASES`; assign these to intended roles in permission data.
- Configure `DB_NAME_PURCHASES` and create the dedicated database locally.

### Sales
- `SalesOrder` stores company, customer, order number, status, subtotal, discount, total, notes, creator, and timestamps.
- `SalesOrderItem` stores product ID, quantity, unit price, and line subtotal.
- Order totals are calculated using decimal arithmetic and currency precision of two decimal places.
- Order numbers are unique within a company.
- Sales APIs are company-scoped and use role permissions.

## 4. Sales ↔ Inventory integration

The current implementation coordinates Sales order lifecycle changes with Inventory using a retryable saga-style workflow. The databases are separate, so a single atomic database transaction cannot cover both domains.

### Sales order statuses

- `DRAFT`
- `CONFIRMATION_PENDING`
- `CONFIRMED`
- `CANCELLATION_PENDING`
- `CANCELLED`

### Intended lifecycle

**Confirm an order**
1. A draft order moves to `CONFIRMATION_PENDING`.
2. Sales requests a multi-item stock deduction through Inventory.
3. Inventory records the operation and stock movements.
4. When Inventory succeeds, Sales moves the order to `CONFIRMED`.
5. If the cross-service operation fails, the pending state remains available for retry/reconciliation.

**Cancel an order**
- A draft order can move directly to `CANCELLED`; no stock is returned because no stock was deducted.
- A confirmed order moves to `CANCELLATION_PENDING`.
- Inventory receives a stock-in operation to restore the quantities.
- On success, Sales moves the order to `CANCELLED`.

### Idempotency and warehouse handling

The current code uses deterministic operation keys:
- `sales-order-{order_id}-confirm-v1`
- `sales-order-{order_id}-cancel-v1`

The confirmation operation uses the company's active default warehouse. Cancellation looks up the warehouse used by the original confirmation movement so stock is returned to that same warehouse.

Important: pending states make failures recoverable, but retry behavior, concurrent requests, and partial-failure scenarios still require thorough tests before this workflow is considered production-ready.

## 5. Work completed / present in the inspected code

The following items were verified in the `feat/sales-inventory-integration` branch during this update:

- Sales order model includes the five lifecycle statuses listed above.
- Sales order and item models include company/order constraints, non-negative monetary checks, and positive quantity checks.
- Sales total calculation rounds each line to two decimal places before summing and validates discounts.
- Sales service defines allowed status transitions.
- Sales API views scope order queries by the authenticated user's company.
- Sales status endpoint coordinates order confirmation/cancellation with Inventory.
- Inventory service validates product existence, active state, and company ownership against the `catalog` database for ordinary stock operations.
- The multi-item stock-in service supports an explicit `allow_inactive_products` option for trusted reversals. This skips only the active-state requirement; product existence and company ownership remain mandatory.
- Sales cancellation uses that reversal-only option so a product deactivated after a successful sale confirmation does not prevent stock restoration.
- Tests cover inactive-product restoration and ensure cross-company products remain rejected.
- Inventory includes multi-item stock-out integration used by Sales.
- Tests exist for Inventory and Sales service/API behavior.

This section records code presence, not a claim that every feature has passed its tests.

## 6. Current test status — verified locally

Latest project-owner test run before the Procurement app was added (2026-12-02):

- Sales suite: **46 tests passed**.
- Full backend suite: **135 tests passed** (`Ran 135 tests in 6.150s`).
- Result: **0 failures, 0 errors**.
- Django system check: no issues.
- PostgreSQL test databases for `catalog`, `inventory`, `crm`, and `sales` were created and destroyed successfully.
- Procurement was added after this verified run and is not included in the 135-test result; its migration and tests must be run locally.

The Sales suite includes retry/recovery behavior, idempotency, stale-instance update/deletion protection, and threaded multi-connection concurrency scenarios for duplicate confirmations, duplicate cancellations, confirm/cancel races, and competing orders for limited stock. Catalogue tests cover cross-company product/category visibility and mutation attempts. Inventory API tests cover warehouse isolation and reject stock operations against another company's warehouse.

The owner also verified Inventory 41/41 and Sales 42/42 before the full run. These results verify the current automated test suite in the owner's local environment. They do not replace a production deployment review, API documentation, frontend workflow testing, or operational checks such as backups and monitoring.

Useful local commands (PowerShell):

```powershell
cd C:\Users\user\StockFlowAI
.\.venv\Scripts\Activate.ps1

python manage.py migrate --database=purchases
python manage.py test purchases.tests
python manage.py test
```

## 7. Remaining work and suggested roadmap

### Priority 1 — Backend API and security review
- [ ] Finish endpoint-by-endpoint review of tenant isolation, permissions, serializers, validation, and error responses.
- [ ] Review warehouse default-selection behavior and lifecycle edge cases.
- [x] Run the warehouse default-selection regression tests locally (Inventory 41/41; full suite 126/126).
- [ ] Review account administration, role assignment, and user lifecycle.
- [ ] Verify migrations and constraints on every database alias from a clean database.
- [ ] Add API documentation (OpenAPI/Swagger) and representative request/response examples.
- [ ] Review audit/history requirements for important business operations.

### Priority 2 — Backend completeness
- [ ] Confirm required business scope with the PFA specification (for example, suppliers, purchase flows, and invoicing).
- [ ] Run procurement migrations and the new procurement test suite locally; implementation is committed but not yet locally verified.
- [ ] Implement goods receipts with partial receipt tracking and idempotent Inventory stock-in; only confirmed receipt quantities may increase stock.
- [ ] Add any missing required endpoints, pagination, filtering, and export.
- [ ] Add integration tests for complete user journeys across Accounts, Catalogue, Inventory, CRM, and Sales.
- [ ] Review configuration, secrets, logging, error reporting, and production security settings.

### Priority 3 — Frontend
- [ ] Define user journeys and dashboard layout.
- [ ] Build authentication and company-aware navigation.
- [ ] Build catalogue, inventory, CRM, and sales screens.
- [ ] Connect the frontend to the REST API.
- [ ] Test workflows from the perspective of real users, including permissions and validation errors.

### Priority 4 — Delivery and PFA documentation
- [ ] Add dashboards and operational reports if required by the project scope.
- [ ] Prepare deployment configuration, environment-variable handling, backups, and monitoring.
- [ ] Prepare UML diagrams (use cases, class/domain model, sequence diagrams, and deployment architecture).
- [ ] Prepare the final PFA report and presentation.

These are roadmap items, not claims that the features are already implemented. Prioritize them against the supervisor's requirements and the approved project scope.

## 8. Development workflow and collaboration rules

- Work incrementally: one feature or one clearly defined issue at a time.
- Explain the purpose and design decision before implementation.
- The project owner applies and runs local code changes; review the resulting code/output together.
- Do not claim local tests were run unless their output is available.
- Do not merge or overwrite branches without explicit approval.
- Update this reference whenever project scope, architecture, implementation status, or test status changes.
- Keep completed, in-progress, blocked, and planned work clearly distinguished.

## 9. Environment notes

Previously reported development environment:
- Python 3.15.2
- Django 6.1.3
- Django REST Framework 3.18.3
- psycopg 3.3.9
- PostgreSQL
- Virtual environment: `.venv`

Re-check installed versions in the active environment if dependency or compatibility issues arise.

## 10. Current review checkpoint

The Sales ↔ Inventory integration and backend regression suite were verified locally at **135/135 passing tests** on 2026-12-02, before Procurement was added. Procurement is a new, unverified addition until its migrations and tests pass locally.

A first-pass code review has inspected:
- Sales order list/detail/status endpoints and lifecycle coordination.
- Sales serializers, monetary calculations, and order-item persistence.
- Inventory models and stock operation services.
- Inventory endpoint routing and serializers.
- Accounts authentication, role permissions, and user creation.
- Catalogue and CRM tenant-scoped endpoints.
- Database router and settings.

The next review should focus on endpoint-specific tenant-isolation and validation tests, warehouse default invariants, and account/role lifecycle. No production-readiness claim is made yet. The frontend has not started.

### Product lifecycle hardening (2026-12-02)

The review identified that Product records were physically deleted by the generic DRF detail endpoint, while Inventory and Sales store product references as scalar IDs in separate databases. A physical deletion could therefore orphan historical stock movements/order items and prevent a later confirmed-order cancellation from restoring stock because reversal validation requires the product record to exist.

- Product detail deletion now deactivates the product (`is_active=False`) and preserves the catalogue row.
- Added a regression test proving the record remains present and inactive after the delete handler runs.
- This change was verified locally as part of the 116-test full suite on 2026-12-02.
### Catalogue tenant-isolation regression coverage (2026-12-02)

Added API-level tests using two companies to verify:
- Product list returns only the authenticated company's products.
- Another company's product detail is hidden (404).
- Another company's product cannot be patched or deleted.
- Product creation cannot reference another company's category.
- Category list and detail are company-scoped.

These six API regression tests passed locally on 2026-12-02: Catalogue suite 7/7 and full backend suite 116/116.
### Inventory tenant-isolation regression coverage (2026-12-02)

Added four API tests using two companies to verify warehouse list scoping, foreign-company warehouse detail isolation, rejection of foreign-company warehouse updates/deletes, and rejection of stock-in attempts targeting another company's warehouse. These four API regression tests passed locally on 2026-12-02: Inventory suite 38/38 and full backend suite 120/120.

### Inventory tenant-isolation verification (2026-12-02)

The project owner ran `python manage.py test inventory.tests` (38/38 passed) and `python manage.py test` (120/120 passed). Django system checks reported no issues. This confirms the newly added warehouse and stock-in cross-company API regression tests in the local PostgreSQL environment.
### Account administration security tests (2026-12-02)

Added three focused view tests (committed; **pending local execution**) covering:
- Non-admin users cannot assign the MANAGER role even when they have the general user-management permission.
- An ADMIN can assign MANAGER, and the created account is forcibly associated with the administrator's company rather than any client-supplied company value.
- User listing explicitly filters by the authenticated user's company.

Expected full-suite count: 123 tests (120 previously verified + 3 new tests).


### Warehouse default-selection safeguards (2026-12-02)

- Warehouse create/update validation prevents a company from having more than one active default warehouse through the API.
- Serializer validation uses the authenticated tenant context; client-supplied company IDs cannot select another tenant.
- Regression tests cover duplicate active defaults, promotion of a second warehouse, and independent defaults for different companies.
- Verified locally: Inventory 41/41 and full backend suite 126/126 passed.

### CRM tenant ownership regression coverage (2026-12-02)

Added two API regression tests to verify that customer and supplier creation ignore a client-supplied `company_id` and persist the authenticated user's company instead. These tests are committed and **pending local execution**. Expected CRM suite: 20 tests; expected full backend suite: 128 tests.

## 11. Expanded professional product scope

The project owner has authorized expanding StockFlowAI beyond the initial catalogue, inventory, CRM, and sales scope. The following is the target product scope for a polished small/medium-business ERP-style application. Items below are **planned**, not implemented, until code and tests are added.

### 11.1 Procurement and purchasing
- Supplier directory and supplier contact/business details.
- Purchase requests and purchase orders with draft, submitted, approved, partially received, received, and cancelled states where appropriate.
- Purchase order lines, quantities, unit costs, discounts, and totals.
- Goods receipt workflow that increases inventory through the Inventory service; receiving must be idempotent and traceable to the purchase order.
- Partial deliveries, backorders, supplier lead times, and purchase history.
- Supplier returns / purchase credit notes as a later phase.
- Permission controls for creating, approving, receiving, and cancelling purchases.

### 11.2 Invoicing and payments
- Sales invoices generated from eligible sales orders, with immutable invoice line snapshots.
- Configurable invoice numbering per company and financial year; no reuse of issued invoice numbers.
- Draft, issued, partially paid, paid, overdue, and cancelled/credited lifecycle states, with controlled transitions.
- Payment recording, payment methods, payment references, due dates, and outstanding balances.
- Credit notes and sales returns in a later phase, linked to the original invoice.
- Company identity and configurable tax fields/rates, currency, payment terms, and invoice footer.
- Moroccan business identifiers and MAD defaults can be supported as configurable company settings. Final tax wording, invoice fields, and numbering rules must be validated against the business's accountant and applicable regulations before production use.

### 11.3 Inventory and warehouse maturity
- Warehouse-to-warehouse transfers with source/destination movements and safe two-sided processing.
- Stock counts and controlled stock adjustments with reasons and audit history.
- Low-stock thresholds and reorder suggestions.
- Batch/lot and expiry tracking only if required by the intended businesses.
- Stock valuation reports (for example, weighted average cost) only after the costing policy is explicitly selected.
- Inventory movement ledger and traceability from purchase receipt and sales fulfilment.

### 11.4 Reporting and analytics
- Sales by period, product, customer, and status.
- Purchases by period and supplier.
- Revenue, discounts, tax, receivables, and payment collection summaries.
- Stock on hand, stock movement, low-stock, and stock valuation reports.
- Customer balances and supplier balances.
- Date filters, company/warehouse filters, pagination, and export limits.
- Dashboard KPI endpoints should aggregate from domain services/read models and enforce tenant scoping; avoid expensive unbounded queries.

### 11.5 Exports and documents
- PDF invoice, credit note, purchase order, and goods-receipt documents.
- Excel exports for filtered sales, purchases, inventory, customers, and suppliers.
- Consistent document templates, company branding, timestamps, currency formatting, and generated document references.
- Validate export permissions, row limits, and formula-injection safety for spreadsheet exports.

### 11.6 Platform quality and operations
- Audit trail for security-sensitive and financially significant actions.
- In-app notifications for low stock, pending approvals, overdue invoices, and failed cross-domain operations.
- Centralized API schema (OpenAPI/Swagger), consistent error format, filtering, pagination, and API versioning policy.
- Role/permission matrix and least-privilege defaults.
- Structured logging, health/readiness checks, backup/restore procedure, environment-based settings, and production deployment documentation.
- Automated tests for tenant isolation, authorization, state transitions, idempotency, concurrency, and end-to-end business workflows.

## 12. Expanded implementation roadmap

Recommended dependency order; deliver each phase with migrations, API endpoints, permissions, tests, and documentation before moving to the next.

1. **Foundation and hardening:** finish CRM tenant tests, account/role lifecycle review, permission matrix, database constraints/migrations, consistent validation/errors, and API documentation baseline.
2. **Procurement:** purchase orders and lines, supplier validation, approval permissions, goods receipts, and idempotent Inventory stock-in integration.
3. **Invoicing and payments:** invoice snapshots and numbering, issue/cancel/credit lifecycle, payment records, balances, and reconciliation with Sales.
4. **Inventory maturity:** warehouse transfers, stock counts, reorder thresholds, and traceability.
5. **Reports and dashboard:** tenant-safe aggregate endpoints and KPI definitions, with query/performance tests.
6. **PDF/Excel documents:** reusable templates and safe exports for invoices, purchases, and reports.
7. **Platform readiness:** audit log, notifications, observability, backup/restore, deployment/security review, and complete regression suite.
8. **Frontend and delivery:** build screens against the stable documented API; prepare UML, architecture diagrams, PFA report, demo scenarios, and presentation.

### Scope and architecture rules

- Preserve the existing database-per-domain approach unless a documented technical review justifies a change.
- Cross-database references remain scalar IDs; validate ownership in the owning domain service.
- Do not use distributed database transactions. Use explicit pending states, idempotency keys, retryable workflows, and reconciliation for cross-domain operations.
- Financial documents must preserve issued snapshots; do not silently recalculate historical invoices when products, customers, or tax settings change.
- Every list/detail/mutation/export/report endpoint must enforce company isolation and role permissions.
- Do not add speculative complexity (for example, multi-currency accounting, payroll, manufacturing, or lot tracking) without a real requirement.
- Treat this roadmap as the approved direction, while confirming legally sensitive invoice/tax rules with the project owner and a qualified accountant.



### API filtering and production security configuration (2026-12-02)

Implemented on `feat/sales-inventory-integration`:

- Inventory stock-balance filters now validate `warehouse_id` and `product_id` as positive integers and return DRF 400 validation errors for malformed values rather than allowing database conversion errors to surface.
- Inventory stock-movement filters now support `warehouse_id`, `product_id`, `date_from`, and `date_to`; dates use `YYYY-MM-DD`, and reversed date ranges are rejected.
- Sales order list now supports exact filters for `status`, `customer_id`, `date_from`, and `date_to`, while retaining tenant-scoped querysets and existing search behavior.
- Sales and inventory filter inputs are validated and malformed filters return clear 400 responses.
- Production HTTPS/security headers are now environment-configurable through `DJANGO_SECURE_SSL_REDIRECT`, `DJANGO_SESSION_COOKIE_SECURE`, `DJANGO_CSRF_COOKIE_SECURE`, `DJANGO_SECURE_HSTS_SECONDS`, `DJANGO_SECURE_HSTS_INCLUDE_SUBDOMAINS`, and `DJANGO_SECURE_HSTS_PRELOAD`. Secure defaults remain compatible with local HTTP development; enable HTTPS flags only when the deployment's TLS/proxy setup is correct. Content-type sniffing protection, same-origin referrer policy, and DENY framing are enabled.
- Added seven API regression tests: three inventory filter-validation tests and four sales list-filter/tenant-isolation tests.

**Verification pending:** These changes have been committed, but the project owner must pull and run the suites locally. The previously verified baseline was 126/126. Together with the two pending CRM tenant-spoof tests and these seven new tests, the expected full-suite count is 135, subject to the actual test discovery count.

Verification: locally confirmed by the user on 2026-12-02: `python manage.py test sales.tests` passed 46/46 tests; full `python manage.py test` passed 135/135 tests. Django system check reported no issues.


### Procurement foundation (2026-12-02)

Added a dedicated procurement domain on the working branch:
- New `purchases` Django app and PostgreSQL database alias (`DB_NAME_PURCHASES`).
- Purchase order and line models with company-scoped order numbering, monetary/quantity constraints, expected delivery date, currency, approval metadata, and product identity snapshots.
- Company-scoped REST endpoints to create/list/detail/update/delete draft purchase orders, submit them, and approve submitted orders.
- Supplier ownership/active-state validation against CRM and product ownership/active-state validation against Catalogue.
- Purchase totals use Decimal arithmetic and two-decimal line rounding; discount cannot exceed subtotal.
- Added serializer/API regression tests for calculations, tenant isolation, spoofed company IDs, and submit/approve workflow.

Implemented and locally verified: goods receipt posting for approved orders, partial receipts, receipt audit snapshots, warehouse/company validation, and idempotent Inventory stock-in. The receipt API requires the `RECEIVE_PURCHASES` permission code; permission records still need to be assigned to the intended roles.


### Goods receipt and Inventory integration (2026-12-02)

Implemented on `feat/sales-inventory-integration` (local verification pending):

- Added `GoodsReceipt` and `GoodsReceiptItem` audit records in the Purchases database.
- Added `POST /api/purchases/orders/<id>/receive/` for approved and partially received purchase orders.
- Validates warehouse ownership and active state through the Inventory stock-in service, validates every purchase-order line belongs to the selected order, and rejects quantities above the outstanding amount.
- Supports partial deliveries. Each received quantity updates the purchase-order line; the order becomes `PARTIALLY_RECEIVED` until all lines are fully received, then `RECEIVED`.
- Inventory updates use `stock_in_many` with a deterministic idempotency key. The inventory request reference includes a digest of the receipt request so a retry cannot silently reuse a key for a different purchase-line allocation.
- Multiple purchase-order lines for the same product are aggregated for the Inventory operation while preserving individual receipt line snapshots.
- Added tests for partial/final receipts, idempotent retries, over-receipt rejection, and foreign-company warehouse rejection.

Permission required: `RECEIVE_PURCHASES`. Assign it to the appropriate role before using the endpoint. The purchase database migration `0002_goods_receipts` must be applied.

**Verification:** User confirmed all local migration checks and tests passed after this batch.


### Supplier returns (2026-12-02)

Implemented on `feat/sales-inventory-integration` (local verification pending):

- Added `SupplierReturn` and `SupplierReturnItem` audit records and migration `0003_supplier_returns`.
- Added `POST /api/purchases/orders/<id>/returns/`, protected by `RETURN_PURCHASES`, to create a pending return request.
- Added `POST /api/purchases/orders/<id>/returns/<return_id>/approve/`, protected by `APPROVE_PURCHASE_RETURNS`; only approval posts the stock deduction.
- Returns reference previously posted goods-receipt lines, not merely ordered quantities. Pending and completed returns reserve the remaining returnable quantity, and the original receipt warehouse is enforced.
- Inventory is deducted through `stock_out_many` on approval, so stock insufficiency is rejected atomically and movements are traceable to the supplier return.
- Deterministic idempotency prevents duplicate stock deductions on retries; reuse of a key with different request data is rejected.
- Added tests for return posting, idempotent retry, over-return rejection, and original-warehouse enforcement.

Assign `RETURN_PURCHASES` and `APPROVE_PURCHASE_RETURNS` to the appropriate roles. Apply migrations `0003_supplier_returns` and `0004_supplier_return_approval` after `0002_goods_receipts`.

**Verification:** User confirmed the complete local verification sequence passed after this batch (expected full suite: 151 tests).


### Sales invoicing and payments (2026-12-02)

Implemented on `feat/sales-inventory-integration`; local verification is pending.

- Added `InvoiceSequence` with a company-scoped counter and row locking for invoice number allocation.
- Added `SalesInvoice` and `SalesInvoiceItem` with customer/product/price/quantity snapshots. Issued invoice lines do not depend on later edits to CRM or Catalog records.
- Added `InvoicePayment` with positive-amount constraints, company-scoped idempotency keys, method, reference, received timestamp, and actor.
- Added `POST /api/sales/orders/<id>/invoice/` to issue one invoice from a CONFIRMED sales order. Repeated requests return the existing invoice.
- Added `GET /api/sales/invoices/` (company-scoped, optional status filter, capped at 200).
- Added `POST /api/sales/invoices/<id>/payments/` to record partial/full payments, reject overpayments, and update invoice status/balance.
- Added migration `sales/0002_invoicing_payments.py` and tests for immutable snapshots, invoice idempotency, partial/full payments, payment idempotency, and overpayment rejection.
- Permission codes required: `MANAGE_INVOICES`, `VIEW_INVOICES`, `RECORD_INVOICE_PAYMENTS`. Assign them to intended roles before enabling the APIs.
- Tax is explicitly stored as zero for now; tax rates, Moroccan tax compliance, credit notes, PDF rendering, and customer statements are not implemented in this batch and must be designed with accountant-approved rules.

Local verification required:
`python manage.py makemigrations --check --dry-run sales`
`python manage.py migrate --database=sales`
`python manage.py test sales.tests`
`python manage.py test`


### Stock counts and low-stock monitoring (2026-12-02)

Implemented on `feat/sales-inventory-integration`; local verification pending:

- Added one-shot, company-scoped physical stock counts. A request records system quantity, physical counted quantity, and variance for each product.
- Count completion and all resulting stock adjustments happen in one Inventory database transaction. Zero variance is recorded without creating a redundant movement.
- Adjustments create immutable `ADJUSTMENT` stock movements; the count and its item snapshots remain protected audit records.
- Count requests use company-scoped idempotency keys; retries with the same payload return the original count, while changed payloads are rejected.
- Added `POST /api/inventory/stock-counts/` and `GET /api/inventory/stock-counts/`, protected by `MANAGE_STOCK` and `VIEW_STOCK`.
- Added `GET /api/inventory/low-stock/`, showing active-warehouse balances where `minimum_stock > 0` and current quantity is at or below the threshold.
- Added service tests for positive/negative/zero variance, audit snapshots, idempotency, payload conflicts, and foreign warehouse rejection.
- Migration: `inventory/0006_stock_counts.py`.

**Verification pending:** run migration checks and Inventory/full test suites locally. Low-stock thresholds currently use the existing `StockBalance.minimum_stock` field; a dedicated threshold-management endpoint can be added in a follow-up if needed.


### Reporting and dashboard APIs (2026-12-02)

Implemented on `feat/sales-inventory-integration`:

- Added a dedicated `reports` app with read-only, tenant-scoped reporting endpoints.
- `GET /api/reports/dashboard/` combines Sales, Inventory, and Procurement KPIs. It requires all three read permissions: `VIEW_INVOICES`, `VIEW_STOCK`, and `VIEW_PURCHASES`.
- `GET /api/reports/sales/overview/` reports issued invoice count, invoiced total, collected amount, outstanding balance, discounts, tax, and subtotal. VOID invoices are excluded. Requires `VIEW_INVOICES`.
- `GET /api/reports/sales/trends/?period=day|month` groups invoice totals and collections by issue date. Requires `VIEW_INVOICES`.
- `GET /api/reports/sales/top-products/` ranks immutable invoice product snapshots by sold quantity and sales subtotal. The `limit` is bounded to 1–50. Requires `VIEW_INVOICES`.
- `GET /api/reports/inventory/summary/` reports units on hand, distinct tracked products, low-stock balance lines, active warehouses, and estimated stock purchase-cost value. Requires `VIEW_STOCK`.
- `GET /api/reports/purchases/summary/` reports purchase-order totals, goods receipts, and supplier-return counts. Requires `VIEW_PURCHASES`.
- Date-filtered reports accept `date_from` and `date_to` in `YYYY-MM-DD` format; defaults to the last 30 calendar days.
- Aggregations query each domain's owning database independently. No cross-database joins are used, and every domain query is filtered by the authenticated company ID.

Metric definitions and limitations:
- Sales revenue is based on non-VOID issued invoices, not draft or unconfirmed sales orders. Invoiced and collected amounts are separate measures.
- Tax remains whatever was stored on the invoice (currently zero under the existing invoice implementation).
- Inventory value is an estimate using current catalogue purchase prices multiplied by on-hand quantities. It is not an accounting valuation method such as FIFO or weighted average cost.
- Purchase ordered total is based on purchase order date and excludes cancelled orders; receipts and supplier returns are counted by their event timestamps.
- Dashboard access is intentionally stricter than individual reports and requires all three domain read permissions.

**Verification pending:** pull the branch and run `python manage.py check`, `python manage.py test reports.tests`, and the full test suite. No schema migration is required for this reporting-only app.

### PDF invoice and Excel report exports (2026-12-02)

Implemented on `feat/sales-inventory-integration`:

- Added `GET /api/sales/invoices/<id>/pdf/`, protected by `VIEW_INVOICES`. It returns a formatted PDF built only from the issued invoice and immutable invoice-item snapshots. Draft and void invoices cannot be exported, and invoice lookup is company-scoped.
- Added Excel workbook exports:
  - `GET /api/reports/exports/sales.xlsx?date_from=YYYY-MM-DD&date_to=YYYY-MM-DD` — non-void invoice headers, totals, paid amounts, and outstanding balances; requires `VIEW_INVOICES`.
  - `GET /api/reports/exports/inventory.xlsx` — active-warehouse stock balances, product snapshots from Catalogue, reorder thresholds, and low-stock flags; requires `VIEW_STOCK`.
  - `GET /api/reports/exports/purchases.xlsx?date_from=YYYY-MM-DD&date_to=YYYY-MM-DD` — non-cancelled purchase orders; requires `VIEW_PURCHASES`.
- Every export is tenant-scoped and capped at 5,000 rows. Date-filtered exports use the reporting API's validated date-range rules.
- Spreadsheet text beginning with formula-triggering characters is escaped to reduce Excel formula-injection risk.
- Added `openpyxl==3.1.5` and `reportlab==4.4.4` to `requirements.txt`.
- Added tests for PDF output, invoice tenant isolation, void-invoice rejection, valid XLSX output, formula escaping, and date validation.

**Local verification required:** run `pip install -r requirements.txt`, then `python manage.py check`, `python manage.py test reports.tests_exports`, `python manage.py test sales.tests_invoice_pdf`, and the full `python manage.py test`. No database migration is required.


### Centralized audit logging (2026-12-02)

Implemented on `feat/sales-inventory-integration`:

- Added an append-only `auditlog` domain stored in the core/default database; it does not create cross-database foreign keys or change the database-per-domain ownership of business records.
- Added middleware that records authenticated API mutations (POST, PUT, PATCH, DELETE), including company ID, actor ID, method, resource/path, response status, request ID, IP address, user agent, and timestamp.
- Request and response bodies are intentionally excluded so passwords, tokens, and personal/financial payloads are not copied into the audit trail.
- Audit persistence errors are logged and do not convert an already completed business response into an HTTP 500.
- Added read-only admin registration and `GET /api/audit/events/`, protected by `VIEW_AUDIT_LOGS`, with company isolation and bounded filters for action, actor, date range, and limit (1–200).
- Added middleware and API tests for mutation capture, body exclusion, company isolation, and invalid filters.
- Migration: `auditlog/0001_initial.py`; apply with `python manage.py migrate --database=default`.
- Permission code: `VIEW_AUDIT_LOGS`; it must be assigned to the intended administrator role before the endpoint can be used.

**Verification pending:** run `python manage.py check`, `python manage.py migrate --database=default`, `python manage.py test auditlog.tests`, then the full `python manage.py test` suite. Audit events are operational API activity records; they do not yet provide field-by-field before/after diffs for every business service operation.

## 9. Audit trail

The backend includes an append-only audit event store in the `default` database.

- `GET /api/audit/events/` lists events for the authenticated user's company.
- Permission required: `VIEW_AUDIT_LOGS`.
- Filters: `action`, `actor_id`, `date_from`, `date_to`, and `limit` (1–200).
- Authenticated API mutations (POST, PUT, PATCH, DELETE) are recorded after the response.
- Request and response bodies are excluded to avoid storing passwords, tokens, personal data, or financial payloads.
- Audit events are routed to the core `default` database only.
- The admin view is read-only; application code should treat events as append-only.
- Add `VIEW_AUDIT_LOGS` to the externally managed permission catalogue and grant it only to authorized roles.
- IP attribution uses server-observed `REMOTE_ADDR`; configure trusted proxy handling before relying on client IPs behind a reverse proxy.

Local verification:

```powershell
python manage.py check
python manage.py migrate --database=default
python manage.py test auditlog.tests
python manage.py test
```

This feature is implemented but is not marked locally verified until these commands pass in the project owner's environment.


## 9. Audit trail (added 2026-12-02)

- Dedicated `auditlog` app; audit events are stored only in the `default` database.
- Authenticated API mutations (`POST`, `PUT`, `PATCH`, `DELETE`) are recorded after the response is produced.
- Captured fields: company/user IDs, action/resource, method/path, response status, request ID, server-observed client IP, user agent, and timestamp.
- Request and response bodies are deliberately not stored to avoid copying passwords, tokens, personal data, or financial payloads into the audit trail.
- The middleware ignores untrusted `X-Forwarded-For` values. Configure trusted proxy handling explicitly at deployment if proxy IP attribution is required.
- Audit event reads are company-scoped and require `VIEW_AUDIT_LOGS`; grant this permission only to appropriate roles in the external permission catalogue.
- Endpoint: `GET /api/audit/events/`; supported filters: `action`, `actor_id`, `date_from`, `date_to`, and `limit` (1–200; default 50).
- The Django admin view is read-only. Audit persistence failures are logged and do not change an already-completed business response.
- Migration: `auditlog.0001_initial`, routed to `default` only.

## 10. Operational health and API reference (added 2026-12-02)

- `GET /api/health/live/`: process liveness; does not query databases.
- `GET /api/health/ready/`: executes `SELECT 1` against `default`, `catalog`, `inventory`, `crm`, `sales`, and `purchases`. Returns HTTP 200 when all are reachable, otherwise HTTP 503. The response reports only `ok` / `unavailable`, never connection details or credentials.
- `GET /api/schema/`: OpenAPI schema.
- `GET /api/docs/`: interactive Swagger UI.
- OpenAPI support uses `drf-spectacular==0.29.0`; install it with `pip install -r requirements.txt` before starting the server.

## 11. Current validation status for the 2026-12-02 backend additions

The audit log, health-check endpoints, and OpenAPI/Swagger integration have been committed to `feat/sales-inventory-integration`. Their automated tests and migrations still require execution in the project owner's local PostgreSQL environment. Do not treat these additions as locally verified until the commands below complete successfully.

```powershell
python -m pip install -r requirements.txt
python manage.py check
python manage.py migrate --database=default
python manage.py test auditlog.tests healthcheck.tests
python manage.py spectacular --validate --file schema.yml
python manage.py test
```

If the audit migration is already applied, Django will report no pending migration. The OpenAPI validation may surface incomplete APIView serializers or schema annotations; resolve those warnings before considering the API reference final.


### Procurement migration alignment (2026-12-02)

- Added migration `purchases.0005_alter_goodsreceipt_status` to align the historical GoodsReceipt status choices with the current model (`PENDING_APPROVAL`, `COMPLETED`; default `COMPLETED`).
- This resolves the model-state drift reported by `makemigrations purchases --dry-run`; apply it on the `purchases` database with `python manage.py migrate --database=purchases`.
- Local migration application and the full suite remain to be verified.


### Login token-rotation concurrency hardening (2026-12-02)

- Login now locks the authenticated account row in the `default` database before rotating its DRF token. This serializes concurrent login requests for the same account and prevents a delete/create race against the one-token-per-user constraint.
- The account's active state is rechecked after acquiring the row lock. If the account was disabled or removed between credential authentication and token creation, login returns the same generic 401 response used for invalid credentials and does not issue a token.
- Token deletion and creation explicitly target the `default` database and remain inside one database transaction.

**Regression coverage added:** focused tests verify the account-row lock is acquired before token rotation and that a disabled account receives no token. **Local verification pending:** run `python manage.py test accounts.tests` and the full `python manage.py test` suite after pulling these commits.


### Invoice payment idempotency payload validation (2026-12-02)

- Reusing a company-scoped payment idempotency key now requires the full meaningful request payload to match: invoice, amount, method, reference, and (when explicitly supplied) received timestamp.
- The reference is normalized once using the same 100-character limit before both comparison and persistence.
- A generated default `received_at` is deliberately not compared on retries when the client omitted that field; otherwise a legitimate retry would conflict with its newly generated timestamp.
- Added regression tests proving changed references and changed explicitly supplied timestamps are rejected without duplicating or altering the recorded payment.

**Local verification pending:** run `python manage.py test sales.tests` and then `python manage.py test`.


### Inventory report aggregation optimization (2026-12-02)

- The inventory summary now aggregates on-hand quantity by product inside the Inventory database before fetching current purchase prices from Catalogue.
- This preserves the existing estimated purchase-cost valuation while reducing the number of balance rows materialized in Python from one per warehouse/product to one per product.
- Added a regression test covering the same product held across multiple warehouses and confirming the combined estimated value.

**Local verification pending:** run `python manage.py test reports.tests` and the full `python manage.py test` suite.


### Multi-database procurement crash-window recovery tests (2026-12-02)

- Added regression coverage that simulates Inventory successfully committing a goods receipt stock-in, followed by a failure before the Purchases transaction can persist its receipt. A retry must reuse the Inventory idempotency operation, create exactly one purchase receipt, and leave exactly one stock movement.
- Added the equivalent recovery test for supplier-return approval: Inventory stock-out commits, Purchases remains pending after the simulated failure, and retry completes the return without deducting stock twice.
- These tests exercise the key cross-database saga guarantee: a retry after an Inventory commit must reconcile the Purchases state without duplicating stock movements.

**Local verification pending:** run `python manage.py test purchases.tests` and then `python manage.py test`.


### Multi-database sales lifecycle crash-window recovery tests (2026-12-02)

- Added confirmation recovery coverage for the exact cross-database crash window: Inventory commits the stock deduction, then Sales fails before changing the order from `CONFIRMATION_PENDING` to `CONFIRMED`. A retry must reconcile the Sales status while preserving one Inventory operation, one stock movement, and one stock deduction.
- Added cancellation recovery coverage for the equivalent restore path: Inventory commits the stock-in, Sales remains `CANCELLATION_PENDING`, and retry completes cancellation without restoring stock twice.
- Together with the procurement recovery tests above, this covers all currently identified business workflows that coordinate a committed Inventory operation with a separate Purchases or Sales state update.
- Inventory warehouse transfers, stock counts, adjustments, and low-stock calculations are Inventory-owned operations; their business writes are confined to the Inventory database. Cross-domain product validation reads Catalog by scalar product ID and does not create cross-database foreign keys or transactions.
- The implementation intentionally uses a retryable saga pattern, not a distributed transaction. A pending Sales/Purchases state after a failed request is recoverable by retrying the same action; operational monitoring/reconciliation of abandoned pending records remains a production operations consideration.

**Local verification required:** run `python manage.py test sales.tests`, `python manage.py test purchases.tests`, and then `python manage.py test`. The previous locally reported baseline was 193 passing tests; do not count these two new regression tests as verified until they pass locally.


### Backend reliability follow-up (2026-12-02)

- The permission synchronization catalogue now includes every permission code referenced by the implemented invoice, procurement, reporting, and audit endpoints. It still creates permission definitions only; role grants remain an explicit administrator decision.
- Purchase-order creation now persists the order header and all order lines in one transaction, preventing an empty draft order if line insertion fails.
- Goods receipts and supplier returns can now be listed through tenant-scoped GET requests on their existing order action routes:
  - `GET /api/purchases/orders/{id}/receive/`
  - `GET /api/purchases/orders/{id}/returns/`
- Pending supplier returns can be cancelled through `POST /api/purchases/orders/{id}/returns/{return_id}/cancel/`. Cancellation releases the reserved return quantity; completed returns cannot be cancelled. The new `CANCELLED` state is represented by Purchases migration `0006_alter_supplierreturn_status`.
- Regression tests were added for permission-catalogue completeness, atomic purchase-order creation, supplier-return cancellation/reservation release, and receipt/return listing.

**Verification pending:** apply the new Purchases migration, run the focused tests, then run the complete multi-database test suite. Existing local data-integrity findings (orphan product references and missing company ID 2 in the auth database) are not automatically repaired by application migrations.

### Multi-database integrity audit command (2026-12-02)

Added `python manage.py audit_multidb_integrity`, a read-only management command that checks:
- Company IDs on company-scoped rows against the canonical `default` database.
- Cross-database product, customer, supplier, warehouse, sales-order, purchase-order, invoice, and payment references.
- Tenant ownership where a source company can be resolved.
- Missing references are reported as FAIL (never silently skipped), and the command exits non-zero when integrity issues exist.

The command does not create companies, rewrite IDs, delete records, or otherwise repair data. Use it first as a diagnostic. Existing orphaned historical references must be investigated and repaired only through an explicit, separately reviewed data-recovery plan.

The latest regression additions for inactive categories and nonexistent product IDs have been committed but still require execution in the project owner's local environment. No local Django test run is claimed for those newest changes.
