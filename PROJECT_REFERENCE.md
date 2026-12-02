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

The domains are separated across databases. Cross-database references are represented by scalar IDs (for example, `product_id`, `customer_id`, and `company_id`) rather than ordinary cross-database foreign keys. Services must validate those references against the owning database.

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
- Customer records are company-scoped.
- Sales validates customer references against the CRM database.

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

Latest project-owner test run on 2026-12-02:

- Accounts suite: **9 tests passed**.
- Full backend suite: **126 tests passed** (`Ran 126 tests in 11.935s`).
- Result: **0 failures, 0 errors**.
- Django system check: no issues.
- PostgreSQL test databases for `catalog`, `inventory`, `crm`, and `sales` were created and destroyed successfully.

The Sales suite includes retry/recovery behavior, idempotency, stale-instance update/deletion protection, and threaded multi-connection concurrency scenarios for duplicate confirmations, duplicate cancellations, confirm/cancel races, and competing orders for limited stock. Catalogue tests cover cross-company product/category visibility and mutation attempts. Inventory API tests cover warehouse isolation and reject stock operations against another company's warehouse.

The owner also verified Inventory 41/41 and Sales 42/42 before the full run. These results verify the current automated test suite in the owner's local environment. They do not replace a production deployment review, API documentation, frontend workflow testing, or operational checks such as backups and monitoring.

Useful local commands (PowerShell):

```powershell
cd C:\Users\user\StockFlowAI
.\.venv\Scripts\Activate.ps1

python manage.py test catalog.tests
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

The Sales ↔ Inventory integration and backend regression suite are verified locally at **126/126 passing tests** as of 2026-12-02. The latest run also passed Inventory 41/41 and Sales 42/42.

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
