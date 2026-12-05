# StockFlowAI — Project Reference

> Living reference for the implemented backend. Update this document when architecture, behavior, verification status, or scope changes.
> Last reviewed: 2026-12-03

## 1. Project overview

StockFlowAI is a multi-company business management / ERP-style backend for small and medium-sized businesses. The current phase focuses on a secure REST API and domain separation. The frontend is a separate, not-yet-completed phase.

Core implemented domains:
- Accounts, companies, users, roles, and permissions.
- Product catalogue and categories.
- Warehouses, stock balances, movements, transfers, stock counts, and low-stock reporting.
- Customers and suppliers.
- Sales orders, invoice snapshots, and invoice payments.
- Purchase orders, goods receipts, and supplier returns.
- Reports, Excel exports, audit events, health checks, and OpenAPI documentation.

## 2. Technology and database architecture

- Python / Django / Django REST Framework.
- PostgreSQL.
- REST API with company-scoped access and role-based permissions.
- Multiple Django database aliases, routed by app label.

| Database alias | Owning domain |
|---|---|
| `default` | Django core, accounts, companies, tokens, audit log |
| `catalog` | Categories and products |
| `inventory` | Warehouses, balances, movements, operations, transfers, counts |
| `crm` | Customers and suppliers |
| `sales` | Sales orders, invoices, invoice sequences, payments |
| `purchases` | Purchase orders, goods receipts, supplier returns |

Cross-database references are stored as scalar IDs (such as `product_id`, `customer_id`, `supplier_id`, and `company_id`) rather than cross-database foreign keys. The owning service must validate referenced records and tenant ownership.

`config/db_routers.py` routes business apps to their owning aliases, keeps auditlog on `default`, and checks intended database placement for relations involving unsaved objects. Cross-database ORM relations are rejected.

**Transaction boundary:** Django transactions are local to one database alias. Sales/Purchases workflows that also mutate Inventory use idempotent, retryable saga-style operations. They are not distributed ACID transactions.

## 3. Implemented domain behavior

### 3.1 Accounts and permissions

- Company-aware users and role-based access control.
- Roles used by the application include ADMIN, MANAGER, and EMPLOYEE.
- User creation takes company ownership from the authenticated administrator, not client-supplied `company_id`.
- Non-admin users cannot assign privileged roles such as MANAGER.
- Login token rotation is serialized by locking the account row in `default`; inactive accounts do not receive tokens.
- `sync_permission_codes` creates/updates permission definitions. It does **not** grant permissions to roles; role grants remain an explicit administrative action.

Permission codes referenced by implemented features include:
- Accounts / catalogue / inventory / CRM / sales: `VIEW_*`, `MANAGE_*` permissions as declared by each view.
- Procurement: `VIEW_PURCHASES`, `MANAGE_PURCHASES`, `APPROVE_PURCHASES`, `RECEIVE_PURCHASES`, `RETURN_PURCHASES`, `APPROVE_PURCHASE_RETURNS`.
- Invoicing: `VIEW_INVOICES`, `MANAGE_INVOICES`, `RECORD_INVOICE_PAYMENTS`.
- Audit: `VIEW_AUDIT_LOGS`.

Never silently grant sensitive permissions to roles.

### 3.2 Catalogue

- Company-scoped categories and products.
- Product creation validates category ownership and rejects inactive categories.
- Product deletion is a soft delete: the record is deactivated rather than physically removed. This preserves scalar references from historical Inventory and Sales records.
- Product ownership and active-state checks are performed against the `catalog` database.

### 3.3 Inventory

- Company-scoped warehouses and stock balances.
- Active default warehouse selection is validated so a company cannot create multiple active defaults through the API.
- Stock-in, stock-out, adjustment, multi-item stock-out, warehouse transfers, stock counts, and low-stock endpoints are implemented.
- Stock operations use idempotency keys where the workflow requires retry safety.
- Inventory validates product existence, company ownership, and active state against Catalogue. Trusted reversal flows may allow inactive products while still requiring existence and matching company ownership.

### 3.4 CRM

- Company-scoped customers and suppliers.
- Create endpoints derive tenant ownership from the authenticated user, ignoring client-supplied company IDs.
- Sales validates customers against CRM; Purchases validates suppliers against CRM.

### 3.5 Sales and invoicing

Sales order statuses:
- `DRAFT`
- `CONFIRMATION_PENDING`
- `CONFIRMED`
- `CANCELLATION_PENDING`
- `CANCELLED`

Sales order totals use decimal arithmetic and two-decimal monetary precision. Order numbers are unique per company. Order/item constraints enforce non-negative monetary values and positive quantities.

**Confirmation workflow**
1. A draft order moves to `CONFIRMATION_PENDING`.
2. The Sales workflow locks the Sales order row.
3. Inventory performs an idempotent multi-item stock deduction using key `sales-order-{order_id}-confirm-v1`.
4. Sales marks the order `CONFIRMED`.
5. If Inventory committed but Sales did not persist its final state, retry reuses the Inventory operation and completes the Sales transition.

**Cancellation workflow**
- Draft orders can be cancelled without stock restoration.
- A pending confirmation can be cancelled directly only when no confirmation StockOperation exists.
- Confirmed orders move to `CANCELLATION_PENDING`; Inventory restores quantities to the warehouse recorded by the original confirmation operation using key `sales-order-{order_id}-cancel-v1`.
- The Sales row lock serializes confirmation/cancellation and cancellation retries.
- Orders with a non-void invoice cannot be cancelled. A void invoice is treated as resolved.
- Product deactivation after a sale does not block trusted stock restoration.

Invoice behavior:
- An invoice is created as an issued immutable snapshot from a confirmed order.
- Invoice numbering uses a per-company sequence protected by a row lock.
- Invoice line snapshots preserve product name, SKU, quantity, and price at issue time.
- Payment recording is company-scoped, idempotent, and rejects overpayment; invoice status advances through issued, partially paid, and paid.
- Eligible unpaid `ISSUED` invoices can be voided through `POST /api/sales/invoices/{id}/void/`, protected by `VOID_INVOICES` and requiring a documented reason. Paid or partially paid invoices are rejected until a refund/credit-note workflow exists.
- Invoice PDF generation and invoice listing are implemented.

### 3.6 Procurement

Purchase order statuses:
- `DRAFT`
- `SUBMITTED`
- `APPROVED`
- `PARTIALLY_RECEIVED`
- `RECEIVED`
- `CANCELLED`

- Purchase order header and lines are created atomically in `purchases`.
- Only draft orders can be edited/deleted; submission and approval are explicit transitions.
- Goods can be received only against approved or partially received orders.
- Partial receipts update received quantities and order status.
- Inventory stock-in is idempotent. If Inventory commits but Purchases fails, retry reconciles without duplicate stock movements.
- Goods receipts can be listed by purchase order.
- Supplier returns are created against goods receipt lines and reserve quantities while pending approval.
- Return approval posts idempotent Inventory stock-out; cancellation is allowed only while pending and releases reserved quantities.
- Completed supplier returns cannot be cancelled.
- Receipt and supplier-return list endpoints are company-scoped.

### 3.7 Reports, exports, audit, and health

- Reports include dashboard, sales overview/trends/top products, inventory summary, and purchases summary.
- Excel exports are available for sales, inventory, and purchases.
- Audit events are append-only and stored in `default`. Authenticated API mutations record metadata after the response; request/response bodies are not stored.
- `GET /api/audit/events/` is company-scoped and requires `VIEW_AUDIT_LOGS`.
- `GET /api/health/live/` checks process liveness without querying databases.
- `GET /api/health/ready/` checks all six database aliases and returns 503 if any are unavailable.
- OpenAPI schema and Swagger UI are exposed at `/api/schema/` and `/api/docs/`.

## 4. Main API routes

Routes below are mounted under the project's API prefix (normally `/api/`). Permissions are enforced by the corresponding views.

| Domain | Routes |
|---|---|
| Accounts | `POST /login/`, `POST /logout/`, `GET /users/`, `POST /users/create/` |
| Catalogue | `/categories/`, `/categories/{id}/`, `/products/`, `/products/{id}/` |
| CRM | `/customers/`, `/customers/{id}/`, `/suppliers/`, `/suppliers/{id}/` |
| Inventory | `/warehouses/`, `/warehouses/{id}/`, `/stock-balances/`, `/stock-movements/`, `/stock-in/`, `/stock-out/`, `/stock-out-many/`, `/stock-adjustment/`, `/transfers/`, `/stock-counts/`, `/low-stock/` |
| Sales | `/sales/orders/`, `/sales/orders/{id}/`, `/sales/orders/{id}/confirm/`, `/sales/orders/{id}/cancel/`, `/sales/orders/{id}/invoice/`, `/sales/invoices/`, `/sales/invoices/{id}/payments/`, `/sales/invoices/{id}/pdf/` |
| Purchases | `/purchases/orders/`, `/purchases/orders/{id}/`, `/submit/`, `/approve/`, `/cancel/`, `/receive/`, `/returns/`, `/returns/{return_id}/approve/`, `/returns/{return_id}/cancel/` |
| Reports | `/reports/dashboard/`, `/reports/sales/overview/`, `/reports/sales/trends/`, `/reports/sales/top-products/`, `/reports/inventory/summary/`, `/reports/purchases/summary/`, `/reports/exports/*.xlsx` |
| Audit / health | `/audit/events/`, `/health/live/`, `/health/ready/` |

For exact request/response schemas, use the OpenAPI schema at `/api/schema/` and Swagger UI at `/api/docs/`.

## 5. Integrity audit

Run:

```powershell
python manage.py audit_multidb_integrity
```

This read-only command checks:
- Company IDs on company-scoped records against canonical companies in `default`.
- Selected cross-database product, customer, supplier, warehouse, sales-order, purchase-order, invoice, and payment references.
- Tenant ownership where the source row's company can be resolved.
- Missing references as failures; it does not silently skip orphan IDs.

It does not create, update, delete, or repair data. It is a focused integrity audit of the references listed in `accounts/management/commands/audit_multidb_integrity.py`, not a universal scanner for every possible relationship. Investigate failures and plan data repair explicitly.

## 5.1 Security and tenant-isolation review (static code review, 2026-12-03)

Reviewed the current branch's account/permission layer and the request paths for Catalogue, Inventory, CRM, Sales/invoicing, Purchases/returns, Reports/exports, and Audit events.

### Controls confirmed in the reviewed code

- Authenticated tenant context is taken from `request.user.company_id`; create endpoints for users, catalogue records, warehouses, CRM records, Sales orders, and Purchase orders do not accept tenant ownership from the request body.
- List and detail querysets for the reviewed business resources are filtered by the authenticated company. Sales order lifecycle, invoice creation, invoice payment, purchase receipt, supplier return, return approval/cancellation, and invoice PDF lookups also include company ownership in their database queries.
- Cross-database reference validation checks company ownership for the customer/supplier/product/warehouse records used by the reviewed workflows. Inventory stock services validate warehouse ownership and product ownership before changing balances.
- Report aggregates, Excel exports, and audit-event queries are company-scoped. Dashboard access requires all three report permissions; export endpoints require their specific permission.
- Permission checks fail closed when a view has no configured permission code. The permission sync command does not silently grant role permissions.
- Excel export text is escaped when it begins with formula-triggering characters.

### Important boundaries / remaining security work

- This is a static review of the current branch, not a penetration test or proof against every possible tenant leak. No obvious cross-tenant object-lookup bypass was identified in the reviewed request paths.
- Tenant isolation is enforced in application querysets and service validation; PostgreSQL row-level security is not configured. Direct database access, future unscoped ORM queries, and background jobs must preserve the same tenant boundary.
- Two-company regression tests now cover the committed Inventory transfer/count/list actions, all three Excel exports, Sales invoice PDF/payment isolation, and nested Purchases receipt/return actions. These passed in the owner's 230-test full-suite run before the newest permission/settings changes; rerun after those changes.
- Role and permission definitions are global catalogue records; effective authorization is based on the roles assigned to the authenticated user. Any future role-management API must not permit self-escalation or cross-company assignment.
- Production startup now requires HTTPS redirect, secure cookies, HSTS, explicit non-wildcard allowed hosts, a strong secret, six distinct database names, and alias-specific database credentials. Local development retains safe HTTP-friendly defaults. Follow `docs/DEPLOYMENT_SECURITY.md`; live TLS/proxy behavior, PostgreSQL role grants, and backup/restore still require infrastructure verification.

**Review result:** no confirmed tenant-isolation vulnerability was found in the inspected endpoints. Treat the controls above as static code-review findings, not a penetration test. The production infrastructure checks and restore drill remain release gates.

### Two-company regression coverage

Additional API regression tests have now been committed to the working branch:

- CRM: customer and supplier creation ignore a spoofed `company_id` and assign the authenticated user's company.
- Sales: a Company 1 user cannot list, export as PDF, or record a payment against a Company 2 invoice; the foreign invoice balance remains unchanged.
- Purchases: a Company 1 user receives 404 for a Company 2 purchase order across detail, submit, approve, cancel, receipt list/create, supplier-return list/create, and nested return approve/cancel routes. The foreign order remains unchanged and no receipt/return is created.

Existing tests already cover catalogue category/product list and detail isolation, inventory warehouse list/detail/update/delete and stock-operation ownership, CRM customer/supplier list/detail/update isolation, sales order list/detail/status actions, purchase-order list/detail, report aggregates, and audit-event listing.

**Verification status:** The project owner ran the full suite after invoice-void additions: **230/230 passed**. After that successful run, three role-permission unit tests and production settings hardening were added. Those latest changes are committed but still require a fresh local full-suite run. Run:

```powershell
python manage.py test crm.tests
python manage.py test sales.tests
python manage.py test purchases.tests
python manage.py test inventory.tests
python manage.py test reports.tests
python manage.py test
```

This extends the two-company matrix but does not prove every endpoint or every export path. Some endpoints remain without dedicated two-company tests; review coverage before describing tenant isolation as exhaustive.

## 6. Local verification status

### Latest verification confirmed by the project owner on 2026-12-03

The owner supplied the following local results from the latest branch:

- `python manage.py test inventory.tests`: **58 tests passed**, 0 failures, 0 errors; Django system check clean.
- `python manage.py test reports.tests`: **12 tests passed**, 0 failures, 0 errors; Django system check clean. This includes Sales, Inventory, and Purchases Excel export tenant-isolation tests.
- `python manage.py test`: **230 tests passed**, 0 failures, 0 errors; runtime 14.309 seconds; Django system check clean.
- `python manage.py audit_multidb_integrity`: **42 checks passed, no integrity issues**. The command explicitly reported read-only mode and performed no inserts, updates, or deletes.
- `python manage.py makemigrations --check --dry-run`: **No changes detected**.
- All six test databases were created and destroyed successfully during the full test run.
- The logged `Readiness database check failed for alias inventory` traceback is expected output from a health-check test that deliberately mocks an unavailable database; the full suite completed with `OK`.

The integrity audit reports PASS for every configured ownership/reference check. Note that several audited tables contain zero rows in the current local database, so those PASS results establish that no orphan/mismatched rows were found among the rows present; they do not demonstrate populated end-to-end workflows. The command is read-only and checks the explicitly configured references, not every possible database relationship.

Previously supplied focused results on the same branch: CRM 21/21, Sales 58/58, and Purchases 22/22 passed.

**Verification status:** the latest full test suite, Inventory tests, Reports tests, integrity audit, and migration check are all green based on the owner's supplied output.

Recommended repeatable verification commands:

```powershell
python manage.py test
python manage.py audit_multidb_integrity
python manage.py makemigrations --check --dry-run
```

## 7. Current GitHub review checkpoint

- Repository: `ssaifedden/StockFlowAI`
- Working branch: `fix/multidb-router-unsaved-relations`
- Pull request: #2, against `feat/sales-inventory-integration`
- PR remains **open and Draft**. Do not merge until the latest tests and final review are complete and the project owner explicitly approves merging.
- The branch includes router hardening, permission catalogue updates, catalogue/inventory/sales/purchases validation, purchase receipt/return lifecycle work, the integrity audit command, and Sales lifecycle recovery fixes.

## 8. Remaining work

### Backend review / completeness
- Extend the two-company regression matrix to any remaining inventory nested/action endpoints and exports not yet covered. CRM, Sales invoice PDF/payment/void actions, Purchases nested receipt/return actions, and the three Excel exports have committed regression coverage; rerun the suite after the latest security/settings changes.
- Review account administration and role lifecycle beyond the currently tested cases, especially any future role-management endpoints.
- Confirm every required cross-database reference is covered by integrity checks.
- Verify migrations from clean databases on all six aliases.
- Add pagination and filtering consistently where required.
- Add a refund/credit-note workflow with payment/refund rules; the current void endpoint deliberately rejects invoices that have any payment records.
- Add broader end-to-end user journey tests and operational reconciliation for abandoned pending saga states.
- Complete and validate the production deployment controls in `docs/DEPLOYMENT_SECURITY.md`, including real TLS/proxy configuration, PostgreSQL role grants, and a successful staging backup restore. The runbook is documented but the infrastructure actions have not yet been performed.

### Frontend
- Define user journeys and dashboard layout.
- Implement authentication and company-aware navigation.
- Build catalogue, inventory, CRM, sales, procurement, invoicing, and reporting screens.
- Connect frontend workflows to the REST API and test permissions/validation from the user's perspective.

### PFA delivery
- Confirm final scope with the supervisor's requirements.
- Prepare UML use-case, class/domain, sequence, component, and deployment diagrams.
- Prepare deployment instructions, test evidence, and final PFA report/presentation.

## 9. Production deployment reference

See `docs/DEPLOYMENT_SECURITY.md` for strict production environment validation, TLS/reverse-proxy requirements, per-database credentials, PostgreSQL least-privilege guidance, deployment checks, six-database backup, and staging restore validation. The runbook is documented; production infrastructure has not yet been configured or restore-tested.

## 10. Development and collaboration rules

- Work incrementally and explain important design decisions.
- Keep code changes on the feature branch; do not overwrite or merge branches without approval.
- The assistant can make repository changes through the connected GitHub integration, but local PostgreSQL-backed Django tests must be run by the project owner.
- Never claim tests passed unless their output is available.
- Keep implemented, pending verification, and planned work clearly distinguished.


## Invoice void workflow

- Added `POST /api/sales/invoices/<invoice_id>/void/`, protected by the dedicated `VOID_INVOICES` permission.
- Requires a non-empty reason (maximum 1000 characters); the reason is recorded in the AuditEvent metadata.
- Only unpaid `ISSUED` invoices with no payment records can be voided. Partially paid and paid invoices are rejected until a refund/credit-note workflow exists.
- Invoice snapshots are retained; only the invoice status changes to `VOID`.
- The Sales database state transition is row-locked and atomic within the Sales database. Audit storage is in the default database and is intentionally not described as cross-database atomic.
- Added regression tests for successful void/audit reason, required reason, paid-invoice rejection, and cross-tenant protection.
- Permission sync adds the permission definition only; administrators must explicitly grant `VOID_INVOICES` to appropriate roles.
- The project owner ran the invoice-void tests (4/4 passed) and then the full suite (230/230 passed) on 2026-12-03. Three role-permission tests and production settings hardening were committed afterward; their local verification is pending.


## 11. AI scope and roadmap (planned)

The AI scope is documented separately and is **planned, not implemented**:

- `docs/AI_ROADMAP.md` defines the agreed AI feature priorities, staged delivery plan, data readiness, evaluation, cost approach, security requirements, and PFA MVP.
- `docs/AI_ARCHITECTURE.md` describes the proposed Django-to-FastAPI boundary, tenant-safe data flow, structured response shape, operational requirements, and open design decisions.

Recommended initial AI MVP:
1. Stock demand/depletion forecasting for products with sufficient history.
2. Explainable replenishment recommendations that require user approval.
3. Sales forecasting with actual-versus-predicted comparison.
4. A read-only, company-aware Business Assistant using approved permission-filtered data tools.

Advanced candidates include anomaly detection, customer churn risk, supplier intelligence, product profitability, document intelligence, financial insights, and natural-language reporting. These remain stretch goals until data readiness, evaluation results, delivery time, and supervisor scope are confirmed.

Django remains the source of truth for identity, company isolation, permissions, and business writes. AI must not have unrestricted database/SQL access or execute consequential business actions without a separate authorized and explicitly confirmed Django request.

Candidate technologies (FastAPI, Pandas, scikit-learn, Statsmodels, Ollama and a suitable local LLM) are proposals only. Model/runtime selection is not finalized; verify real data suitability, performance, and licenses before implementation.

**Current AI status:** roadmap and design proposal documented; AI service, models, endpoints, and AI frontend are not implemented. Do not report AI features as completed until implementation, tests, model evaluation, security review, and documentation are available.
