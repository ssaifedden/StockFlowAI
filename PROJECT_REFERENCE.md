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

## 6. Current test status — full suite passing

Latest local test output supplied by the project owner:

- `Found 94 test(s)`.
- `Ran 94 tests in 4.891s`.
- Result: `OK`.
- Django system check: no issues.
- Test databases for `catalog`, `inventory`, `crm`, and `sales` were created and destroyed successfully.

The earlier Inventory product-ID fixture issue and DRF throttling test-user fixtures were corrected in test code. Production validation and throttling were not weakened. This confirms the current 94-test suite passes locally; it does not by itself prove untested failure-recovery, concurrency, deployment, or frontend workflows are production-ready.

### Verified test result
All 94 tests passed in the latest user-provided full-suite run. Do not retain the earlier 61-test/27-error or 94-test/2-error results as the current status.

Useful local commands (PowerShell):

```powershell
cd C:\Users\user\StockFlowAI
.\.venv\Scripts\Activate.ps1

python manage.py test inventory.tests
python manage.py test sales.tests
python manage.py test inventory.tests sales.tests
python manage.py test
```

Do not record tests as passing until the actual command output confirms it.

## 7. Remaining work and suggested roadmap

### Priority 1 — Stabilize the current integration
- [ ] Resolve Inventory test fixture/product-ID validation errors.
- [ ] Resolve Sales test user/throttle errors without weakening production security.
- [ ] Verify all existing Inventory and Sales tests pass.
- [ ] Add tests for retrying confirmation after an Inventory failure.
- [ ] Add tests for retrying cancellation after an Inventory failure.
- [ ] Add tests for repeated requests and idempotency (no duplicate stock movements).
- [ ] Add tests for missing default warehouse, insufficient stock, inactive products, and cross-company product references.
- [ ] Review concurrency/race conditions around simultaneous confirm/cancel requests.
- [ ] Run the complete backend test suite.

### Priority 2 — Complete backend functionality
- [ ] Review all API endpoints, serializers, permissions, validation, and database routing.
- [ ] Ensure every company-scoped endpoint prevents cross-company access.
- [ ] Verify database migrations and constraints across all database aliases.
- [ ] Add consistent API error responses and useful validation messages.
- [ ] Add API documentation and representative request/response examples.
- [ ] Review audit/history requirements for important business operations.

### Priority 3 — Frontend
- [ ] Define the user journeys and dashboard layout.
- [ ] Build authentication and company-aware navigation.
- [ ] Build catalogue, inventory, CRM, and sales screens.
- [ ] Connect the frontend to the REST API.
- [ ] Test workflows from the perspective of a real user, including permissions and validation errors.

### Priority 4 — Business features and delivery
- [ ] Complete invoicing and sales-document workflows.
- [ ] Add dashboards and operational reports.
- [ ] Add search, filtering, pagination, and export where needed.
- [ ] Add deployment configuration, environment-variable handling, logging, backups, and production security review.
- [ ] Prepare user documentation and the academic PFA report/UML diagrams.

These are roadmap items, not claims that the features are already implemented. Prioritize them with the supervisor's requirements and the actual project scope.

## 8. Development workflow and collaboration rules

- Work incrementally: one feature or one clearly defined bug at a time.
- Explain the purpose and design decision before asking for implementation.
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

---

## 10. Current next step

The project owner has now confirmed **103/103 tests passing locally** on 2026-12-02 (`python manage.py test`, 5.789s, no Django system-check issues).

Concurrency review identified a stale-instance deletion race: DRF could load a draft order, then a concurrent request could move the database row into confirmation while the delete handler still checked the stale in-memory status. The delete path now opens a Sales transaction, re-reads the order with `select_for_update()`, verifies that the current database status is still DRAFT, and only then deletes it. A regression test simulates the stale-instance scenario and verifies the pending order remains in the database.

The new deletion-lock fix and regression test have been committed to `feat/sales-inventory-integration` and are **pending local test execution**. Next, pull and run the Sales tests and full suite. After that, add true concurrent-request tests (separate DB connections/threads against PostgreSQL) for simultaneous confirmation, simultaneous cancellation, and confirm-versus-cancel; also review order-item immutability and stale updates. Existing idempotency tests verify sequential retries, not every real concurrent interleaving.


### Additional test-fixture fixes (2026-12-02)
- CRM API test user now includes `pk` so DRF `UserRateThrottle` can identify authenticated test users.
- Inventory tenant-isolation and warehouse-detail API test users now include `pk` for the same reason.
- Accounts logout test user now includes `pk`.
- CreateUserSerializer password-policy test now initializes the serializer with input data, ensuring `initial_data` exists before directly invoking `validate_password()`.
- These are test-only fixture corrections. They have been committed but are pending local test verification; do not consider the suite passing until the user runs it against the pulled branch.

- Latest full-suite run: 94 tests, 92 passed and 2 errored. Both remaining errors were in `crm/test_tenant_ownership.py`: its authenticated `SimpleNamespace` lacked `pk`, triggering DRF `UserRateThrottle`. Added `pk=10` to that fixture in commit `e58f65c`; rerun full suite after pulling to verify.


### Test status update (2026-12-02)
- Project owner ran `python manage.py test` locally after pulling the CRM test fixture correction.
- Result: **94 tests passed, 0 failures, 0 errors** (`Ran 94 tests in 4.891s`, `OK`).
- The next work is no longer fixing the existing suite; it is adding coverage and hardening cross-database saga recovery, idempotency, and concurrency.


### Sales cancellation recovery hardening (2026-12-02)
- Added `require_active` to catalog product validation; it defaults to `True`, preserving normal stock-operation behavior.
- Added `allow_inactive_products=False` to `stock_in_many`. When enabled, the service still verifies that each product exists and belongs to the same company; it only permits the inactive state.
- Sales order cancellation enables this option because it reverses a previously successful stock deduction rather than initiating a new sale.
- Added tests for restoring stock to an inactive product, rejecting inactive products through the default stock-in path, rejecting cross-company products even in reversal mode, and cancelling a confirmed order after product deactivation.
- These changes have been committed to `feat/sales-inventory-integration`; local tests have not yet been run against these commits.


### Saga retry and recovery test coverage (2026-12-02)
- Added Sales API tests proving a confirmation can be retried from `CONFIRMATION_PENDING` after a temporary Inventory service failure.
- Added Sales API tests proving cancellation can be retried from `CANCELLATION_PENDING` after a temporary Inventory service failure.
- Added recovery coverage for a missing active default warehouse: the order remains pending and succeeds after the warehouse is restored.
- Added recovery coverage for insufficient stock: no partial deduction occurs, the order remains pending, and retry succeeds after stock is replenished.
- These are newly committed tests and must be run locally before marking them verified. Expected targeted suite count has increased by four from the last reported 64 tests.


### Retry-test correction (2026-12-02)
- The first local run of the 68 targeted tests exposed two incorrect test expectations, not a production regression: the retry mocks returned `None` instead of executing the real Inventory service, so no stock movement occurred on retry.
- Updated both retry tests so the first attempt raises a temporary validation error and the second attempt calls the real `stock_out_many` / `stock_in_many` service. This now verifies the actual stock mutation and retry behavior.
- The corrected tests are committed but require another local run before verification.


### Inventory-success / Sales-finalization retry coverage (2026-12-02)
- Added a confirmation recovery test that simulates the saga gap where Inventory has already committed the stock deduction but the Sales order is still `CONFIRMATION_PENDING`. Retrying confirmation must finalize the order without a second deduction.
- Added the equivalent cancellation recovery test: Inventory stock restoration already exists while the Sales order remains `CANCELLATION_PENDING`; retry must finalize cancellation without restoring stock twice.
- These tests exercise the stable per-order idempotency keys through the Sales API. They are committed but pending local execution.


### Idempotency-test import fix (2026-12-02)
- The first local run of the 70 targeted tests exposed two test-only `NameError` errors: `StockMovement` was referenced by the new Sales API tests but not imported in `sales/tests.py`.
- Added the missing import. No production behavior was changed. The corrected suite is pending local rerun.


### Sales update concurrency regression coverage (2026-12-02)
- Reviewed the Sales order update path alongside confirmation and deletion locking.
- The serializer already re-reads and locks the current SalesOrder row inside the Sales transaction before modifying it, then rejects updates unless the persisted status is still DRAFT.
- Added a deterministic regression test for the stale-instance race: the API loads a DRAFT instance, confirmation moves the database row to CONFIRMATION_PENDING, and the stale serializer update must be rejected without overwriting the order notes.
- Test is committed to `feat/sales-inventory-integration`; local execution is pending.
- The confirmation/cancellation lifecycle currently serializes status transitions with a Sales row lock. Inventory multi-item operations use idempotency records and lock the warehouse/balances within the Inventory transaction. These code paths have been reviewed, but real multi-connection PostgreSQL stress tests for concurrent confirm/cancel and competing orders remain outstanding.
- Do not describe the concurrency review as complete until those PostgreSQL tests have been implemented and run.


### PostgreSQL concurrency test suite added (2026-12-02)
- Added a `TransactionTestCase` suite using independent worker-thread database connections for the Sales ↔ Inventory lifecycle.
- Coverage includes duplicate concurrent confirmations, duplicate concurrent cancellations, confirmation racing cancellation, and two orders competing for insufficient shared stock.
- Assertions focus on business invariants: a single idempotent operation per order/action, no duplicate movements, no overselling, and a consistent final Sales status/Inventory balance across valid request interleavings.
- Added a stale serializer-instance regression test proving an order update loaded while DRAFT cannot overwrite the row after confirmation has moved it to CONFIRMATION_PENDING.
- All new tests are committed but **not yet executed locally**. Run the targeted Sales suite first, then the complete suite. If the threaded tests expose backend-specific behavior or timing issues, fix those before treating concurrency as verified.
