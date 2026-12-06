# StockFlowAI — Project Reference

> **The single living reference for the project.** Every change to the code, infrastructure or scope must be reflected here, and recorded in the [Change log](#12-change-log) at the end.
> Last reviewed: 2026-12-06 · Single branch: `main` (all earlier feature branches merged into it; a git bundle of every old branch is kept outside the repository)

## 0. Status at a glance

| Area | Status |
|---|---|
| Microservices migration | ✅ **100% microservices** (2026-12-05): 10 services (auth, catalog, crm, inventory, sales, purchases, reporting, documents, audit, ai) behind one gateway. The monolith code is retired (git tag `legacy-monolith-final`); the gateway has no fallback. |
| Messaging | RabbitMQ topic exchange `stockflow.events`, transactional Outbox + idempotent Inbox, Sagas for Sales/Purchases ↔ Inventory |
| Audit trail | ✅ Audit Service (2026-12-05) — every service publishes `audit.<service>.api_mutation` events |
| API documentation | ✅ OpenAPI per service, aggregated Swagger UI at `http://localhost:8080/api/docs/` |
| Frontend | React 19 + TypeScript + Vite + React Query + Tailwind + Recharts; all domain pages + audit trail; permission-aware menu; every page in EN/FR/AR (RTL); shared confirm dialog, status badges, empty states; Prettier + Vitest in CI |
| Document intelligence | ✅ Local Tesseract OCR by default (FR/EN/AR): ICE, number, date, order reference, HT/TVA/TTC and invoice lines, human review, one-click supplier-invoice draft linked to its order, three-way match. Measured: 100 % of fields on digital PDFs, 93 % on simulated scans |
| AI | ✅ AI Service (2026-12-06): demand forecast (3 statistical models + a gradient-boosting ML model, backtested), measured supplier lead times, reorder points, draft purchase orders approved by a person; AI insights page. Assistant not planned (section 8) |
| Observability (metrics, tracing, central logs) | ❌ Not started |
| CI | GitHub Actions: Django tests, frontend build, full microservices Compose validation |

## 1. Project overview

StockFlowAI is a multi-company (multi-tenant) ERP for small and medium-sized businesses, built as the author's PFA. It covers:
- Accounts, companies, users, roles and permissions.
- Product catalogue and categories.
- Warehouses, stock balances, movements, transfers, stock counts and low-stock reporting.
- Customers and suppliers.
- Sales orders, invoices, payments, voids and PDF generation.
- Purchase orders, goods receipts, supplier returns and supplier-invoice drafts with three-way matching.
- Reports and Excel exports fed by events.
- Document upload, OCR extraction and human review.
- An append-only audit trail.

## 2. Architecture

### 2.1 Overview

```
                    ┌──────────────┐
  React frontend ──►│ API Gateway  │ nginx :8080 — routing, X-Request-ID, blocks /internal/
                    └──────┬───────┘
     ┌──────────┬──────────┼──────────┬──────────┬──────────┬──────────┬──────────┬──────────┐
   auth      catalog      crm     inventory    sales    purchases  reporting  documents    audit
     │          │          │          │          │          │          │          │          │
   own PostgreSQL database per service (no shared tables, no cross-service foreign keys)
                                      │          │          │          ▲          │          ▲
                                      └── outbox ┴── outbox ┘          │          │          │
                                                 ▼                     │          │          │
                                   RabbitMQ  exchange stockflow.events ┴──────────┴──────────┘
```

- **Synchronous:** REST over HTTP. Public calls go through the gateway; service-to-service calls use private `/internal/` endpoints protected by a shared service secret and blocked at the gateway.
- **Authentication:** clients send `Authorization: Token <token>` issued by the Auth Service. Each service validates it through Auth Service introspection (`/api/auth/internal/introspect/`) and receives the user's company, roles and permission codes.
- **Asynchronous:** each producer writes an Outbox row in the same local transaction as the business change; an outbox worker publishes it to RabbitMQ with publisher confirms. Consumers record an Inbox row per `(event_id, consumer)` so redelivery is harmless, with retry and dead-letter queues.
- **Distributed workflows:** Sales confirmation/cancellation and Purchases receipt/return use persisted Sagas (`SagaExecution`/`SagaStep`) with leases, bounded retries, stable Inventory idempotency keys and compensation.
- **Tenant isolation:** every service filters by the authenticated `company_id`; client-supplied company IDs are ignored.

### 2.2 Services

| Service | Code | Database | Owns | Gateway prefix | Extra workers |
|---|---|---|---|---|---|
| Auth | `services/auth-service` | `stockflow_auth` | Companies, users, roles, permissions, tokens | `/api/auth/` | `auth-audit-outbox-worker` |
| Catalog | `services/catalog-service` | `stockflow_catalog` | Categories, products, SKU, VAT rate | `/api/catalog/` | `catalog-audit-outbox-worker` |
| CRM | `services/crm-service` | `stockflow_crm` | Customers, suppliers (ICE lookup) | `/api/crm/` | `crm-audit-outbox-worker` |
| Inventory | `services/inventory-service` | `stockflow_inventory` | Warehouses, balances, movements, transfers, counts | `/api/inventory/` | `inventory-outbox-worker` |
| Sales | `services/sales-service` | `stockflow_sales` | Orders, invoices, numbering, payments, PDF | `/api/sales/` | `sales-outbox-worker`, `sales-saga-reconciler` |
| Purchases | `services/purchases-service` | `stockflow_purchases` | Purchase orders, receipts, returns, supplier-invoice drafts | `/api/purchases/` | `purchases-outbox-worker`, `purchases-saga-reconciler` |
| Reporting | `services/reporting-service` | `stockflow_reporting` | Event-fed read models, Excel exports | `/api/reports/` | `reporting-event-consumer`, `reporting-archive-worker` |
| Documents | `services/document-service` | `stockflow_documents` | Files, OCR extraction, field review | `/api/documents/` | `documents-worker`, `documents-outbox`, `documents-audit-outbox-worker` |
| Audit | `services/audit-service` | `stockflow_audit` | Append-only audit trail | `/api/audit/` | `audit-event-consumer` |
| AI | `services/ai-service` | `stockflow_ai` | Event-fed demand, purchase and lead-time projections; forecasts and replenishment proposals | `/api/ai/` | `ai-event-consumer` (backfill from Reporting, then live) |
| Gateway | `infra/gateway` | — | Routing only | — | — |

Shared code, copied into each image:
- `services/eventing/`: Outbox, Inbox, Saga models, publisher, consumer, audit middleware.
- `services/common/stockflow_common/`: readiness probe (`/api/<prefix>/health/`, checks the database) and OpenAPI glue (`/api/<prefix>/schema/`, token auth scheme, hides `/internal/` routes).

The gateway resolves service names through Docker DNS at request time (`resolver 127.0.0.11`), so recreated containers are reached without restarting it.

### 2.3 Events

| Routing key family | Producer | Consumers |
|---|---|---|
| `sales.#` | Sales | Reporting |
| `purchases.#` | Purchases | Reporting |
| `inventory.#` | Inventory | Reporting |
| `audit.<service>.api_mutation` | Every service except Reporting | Audit |
| `inventory.stock_out/stock_in.completed`, `purchases.order.approved/cancelled`, `purchases.goods_receipt.completed` | Inventory, Purchases | AI (queue `stockflow.ai`) |
| `#` (all) | — | Reporting archive worker (JSONL archive) |

Envelope: `event_id`, `event_type`, `aggregate_type`, `aggregate_id`, `occurred_at`, `payload`.

### 2.4 Audit trail

`eventing.audit.AuditOutboxMiddleware` is installed in auth, catalog, crm, inventory, sales, purchases and documents. After every authenticated `POST/PUT/PATCH/DELETE` under `/api/` (excluding `/internal/`), it writes an outbox event with service, company, actor, action, path, status, request id, IP and user agent — never bodies. The Audit Service consumes queue `stockflow.audit` and stores rows that cannot be updated or deleted through the ORM. Details: `services/audit-service/README.md`.

## 3. Running and verifying locally

```powershell
# one-time: create .env with all required secrets
powershell -File scripts/prepare-microservices-env.ps1
$env:COMPOSE_BAKE = "false"   # avoids a Docker bake privilege prompt on Windows
docker compose --env-file .env -f infra/docker-compose.microservices.yml up -d --build --wait
```

- Gateway: `http://localhost:8080` (`GATEWAY_PORT`), API reference (Swagger): `http://localhost:8080/api/docs/`, RabbitMQ UI: `http://127.0.0.1:15672`.
- Frontend: `cd frontend; npm install; npm run dev` (Vite proxies `/api`).
- Tests for one service: `docker compose --env-file .env -f infra/docker-compose.microservices.yml exec <name>-service python manage.py test`.
- Demo data: fictional company **Zellige Tech Distribution SARL** with 90 days of activity. Full reset and reseed in `scripts/demo/README.md` (`down -v`, `up`, `seed_demo_company` in auth-service → `test-users-credentials.txt`, then `python scripts/demo/seed_demo.py`).
- Demo accounts (passwords only in the untracked `test-users-credentials.txt`): `yassine.amrani@zellige-tech.test` (ADMIN), `salma.bennani@zellige-tech.test` (MANAGER), `omar.idrissi@zellige-tech.test` (EMPLOYEE). Re-running `seed_demo_company` re-syncs role permissions without changing passwords.

## 4. Business rules by domain

These rules were first implemented in the monolith and are now owned by the extracted services listed in section 2.

### 4.1 Accounts and permissions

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
- Company profile: `MANAGE_COMPANY` (edit name, address, ICE, IF, RC, TP, bank details, payment terms printed on invoices). Every member can read it through `GET /api/auth/company/`; other services read it through `GET /api/auth/internal/company/{id}/` (service secret).
- User administration: `MANAGE_USERS` (frontend page `/users`): list, create, change role, deactivate. Users cannot deactivate themselves or change their own role; only an ADMIN may grant or change ADMIN/MANAGER accounts.

Never silently grant sensitive permissions to roles.

### 4.2 Catalogue

- Company-scoped categories and products.
- Product creation validates category ownership and rejects inactive categories.
- Product deletion is a soft delete: the record is deactivated rather than physically removed. This preserves scalar references from historical Inventory and Sales records.
- Product ownership and active-state checks are performed against the `catalog` database.

### 4.3 Inventory

- Company-scoped warehouses and stock balances.
- Active default warehouse selection is validated so a company cannot create multiple active defaults through the API.
- Stock-in, stock-out, adjustment, multi-item stock-out, warehouse transfers, stock counts, and low-stock endpoints are implemented.
- Stock operations use idempotency keys where the workflow requires retry safety.
- Inventory validates product existence, company ownership, and active state against Catalogue. Trusted reversal flows may allow inactive products while still requiring existence and matching company ownership.

### 4.4 CRM

- Company-scoped customers and suppliers.
- Create endpoints derive tenant ownership from the authenticated user, ignoring client-supplied company IDs.
- Sales validates customers against CRM; Purchases validates suppliers against CRM.

### 4.5 Sales and invoicing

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
- Invoice line snapshots preserve product name, SKU, quantity, price **and VAT rate** at issue time.
- **VAT (TVA):** each line takes the product's catalogue rate (20 % by default). The order discount is spread over the lines in proportion to their amount (last line takes the rounding remainder) and VAT is charged on the net amount; the same rule as Purchases. Invoice `subtotal` and `discount` are excl. VAT, `tax_total` is the VAT, `total` is incl. VAT (TTC) and is what payments settle. Responses include `tax_rate`/`tax_amount` per line and a `tax_breakdown` per rate. Sales **orders** stay excl. VAT.
- Payment recording is company-scoped, idempotent, and rejects overpayment; invoice status advances through issued, partially paid, and paid.
- Eligible unpaid `ISSUED` invoices can be voided through `POST /api/sales/invoices/{id}/void/`, protected by `VOID_INVOICES` and requiring a documented reason. Paid or partially paid invoices are rejected until a refund/credit-note workflow exists.
- Invoice PDF (French): seller identity (name, address, ICE, IF, RC, TP, bank details, payment terms) read from the Auth company profile, VAT column per line, VAT per rate, Total HT / Total TVA / Total TTC.

### 4.6 Procurement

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

### 4.7 Reports, exports, audit, and health

- Reports include dashboard, sales overview/trends/top products, inventory summary, and purchases summary.
- Excel exports are available for sales, inventory, and purchases.
- Audit events are append-only and owned by the **Audit Service** (see 2.4). Authenticated API mutations in every service are recorded after the response; request/response bodies are never stored.
- `GET /api/audit/events/` is company-scoped and requires `VIEW_AUDIT_LOGS`.
- `GET /api/health/live/` checks process liveness without querying databases.
- `GET /api/health/ready/` checks all six database aliases and returns 503 if any are unavailable.
- OpenAPI schema and Swagger UI are exposed at `/api/schema/` and `/api/docs/`.

### 4.8 Invoice void workflow

- Added `POST /api/sales/invoices/<invoice_id>/void/`, protected by the dedicated `VOID_INVOICES` permission.
- Requires a non-empty reason (maximum 1000 characters); the reason is recorded in the AuditEvent metadata.
- Only unpaid `ISSUED` invoices with no payment records can be voided. Partially paid and paid invoices are rejected until a refund/credit-note workflow exists.
- Invoice snapshots are retained; only the invoice status changes to `VOID`.
- The Sales database state transition is row-locked and atomic within the Sales database. In the monolith the audit row lived in the `default` database; in the microservices the audit event is published by the Sales service outbox to the Audit Service. Neither is atomic with the invoice change.
- Added regression tests for successful void/audit reason, required reason, paid-invoice rejection, and cross-tenant protection.
- Permission sync adds the permission definition only; administrators must explicitly grant `VOID_INVOICES` to appropriate roles.
- The project owner ran the invoice-void tests (4/4 passed) and then the full suite (230/230 passed) on 2026-12-03. Three role-permission tests and production settings hardening were committed afterward; their local verification is pending.

## 5. API routes

Every route is reached through the gateway under the service prefix in section 2.2. The interactive reference for all services is `http://localhost:8080/api/docs/` (each service publishes `GET /api/<prefix>/schema/`). Views written as plain `APIView` without a serializer appear without a request body in the schema (drf-spectacular warns about them); adding serializers to those views is a documentation improvement still to do.

| Domain | Main routes |
|---|---|
| Auth | `POST /api/auth/login/`, `POST /api/auth/logout/`, `GET /api/auth/me/` (id, company, roles, permissions), `/api/auth/users/` |
| Catalog | `/api/catalog/categories/`, `/api/catalog/products/` |
| CRM | `/api/crm/customers/`, `/api/crm/suppliers/` |
| Inventory | `/warehouses/`, `/stock-balances/`, `/stock-movements/`, `/stock-in/`, `/stock-out/`, `/stock-out-many/`, `/stock-adjustment/`, `/transfers/`, `/stock-counts/`, `/low-stock/` under `/api/inventory/` |
| Sales | `/api/sales/orders/` (+ `confirm`, `cancel`, `invoice`), `/api/sales/invoices/` (+ `payments`, `pdf`, `void`) |
| Purchases | `/api/purchases/orders/` (+ `submit`, `approve`, `cancel`, `receive`, `returns`), `/api/purchases/supplier-invoice-drafts/` (+ `from-document`, `lines`, `match`, `approve`, `link-order`) |
| Reports | `/api/reports/dashboard/`, `/sales/overview/`, `/sales/trends/`, `/sales/top-products/`, `/inventory/summary/`, `/purchases/summary/`, exports |
| Documents | `/api/documents/` (upload, list, download, archive, extraction, review) |
| Audit | `GET /api/audit/events/` |
| AI | `GET /api/ai/replenishment/`, `GET /api/ai/forecast/<product_id>/` |
| Health | `GET /api/<prefix>/health/` readiness per service (database check, 200/503); `GET /health/` liveness inside each container and on the gateway |
| Docs | `GET /api/docs/` (Swagger UI), `GET /api/<prefix>/schema/` (OpenAPI 3) |

## 6. Security summary

- Token authentication issued by Auth Service; permissions are explicit codes (`VIEW_*`, `MANAGE_*`, `APPROVE_PURCHASES`, `VOID_INVOICES`, `VIEW_AUDIT_LOGS`, ...). `sync_permission_codes` never silently grants permissions to roles.
- Tenant scope always comes from the authenticated principal.
- Gateway returns 404 for every `/internal/` path and for token introspection.
- Secrets come from `.env` (never committed); `.env.example` lists every key.
- Known gaps: token introspection on every request (no cache, Auth Service is a hard dependency), rate limiting only on Auth Service, no PostgreSQL row-level security. See section 7.

## 7. Roadmap — 100% microservices and PFA polish

Legend: ✅ done · 🔄 in progress · ⬜ to do

**Current plan (2026-12-06): `docs/PFA_PLAN.md`** — ✅ phase 1 business correctness (VAT on sales invoices, users page, company settings) → ✅ phase 2 every page translated (EN/FR/AR, RTL) and shared UI pieces → ✅ phase 3 AI Service (forecast, days of stock, reorder points, draft purchase orders) → ✅ phase 4 OCR flow end to end → ✅ phase 5 robustness and tests → ✅ phase 6 alerts, monitoring and deployment guide. Sections 7.1–7.3 below are the earlier checklist.

### 7.1 Finish the migration (retire the monolith)
- ✅ Extract auth, catalog, crm, inventory, sales, purchases, reporting, documents.
- ✅ Extract the audit trail into the Audit Service (2026-12-05).
- ✅ Per-service OpenAPI schemas, aggregated Swagger UI at the gateway (2026-12-05).
- ✅ Per-service readiness endpoint through the gateway (2026-12-05). A frontend "system status" page over these endpoints is a possible extra.
- ✅ Gateway `/api/` fallback removed, tag `legacy-monolith-final`, root Django apps deleted (2026-12-05).
- ⬜ Run `import_legacy_*` / `audit_legacy_*` against real monolith data if that data must be kept (operational step, see `docs/MICROSERVICES_MIGRATION_RUNBOOK.md`).

### 7.2 Engineering quality
- ✅ Shared `services/common/stockflow_common` package: health, OpenAPI, token authentication with a 30 s introspection cache, permission checks (2026-12-06; the nine copies of `authentication.py` and seven of `permissions.py` were removed).
- ⬜ Signed JWT (RS256 + JWKS) or cached introspection to remove the per-request Auth Service call.
- ⬜ Rate limiting at the gateway.
- ✅ Frontend unit tests (Vitest) and formatting gate (Prettier) in CI.
- ✅ Service tests for catalog (29), CRM (28) and inventory (44), and a Playwright E2E test of the sales flow run in CI (2026-12-06). ⬜ Contract tests, k6 load test (optional).

### 7.3 PFA differentiators
- ⬜ AI Service: demand/stock-out forecasting, replenishment recommendations, sales forecast, read-only assistant (section 8).
- ⬜ Observability: Prometheus + Grafana, structured logs, OpenTelemetry tracing (Jaeger).
- ⬜ Notification Service: low-stock / payment / failed-saga alerts by email and WebSocket.
- ✅ Frontend audit-trail page (2026-12-05).
- ⬜ Frontend AI Center.
- ⬜ Optional: Kubernetes (Helm) deployment and image publishing in CI.
- ⬜ Report material: C4 diagrams, saga sequence diagrams, monolith vs microservices comparison.

## 8. AI

**Implemented (2026-12-06): explainable replenishment** in `services/ai-service` (method, formulas and endpoints in its README) and the frontend page `/ai` (AI insights) with a stock-risk card on the dashboard.

- Demand per product comes from sales stock movements (event-fed projection, backfilled from Reporting when the service starts late).
- Three statistical models (28-day moving average, weekly exponential smoothing with a weekday profile, Croston-SBA) and one **machine-learning model** (scikit-learn gradient boosting, trained on all of a company's products with scale-free features, `ai/ml.py`) are backtested on the last 28 days with WAPE on weekly totals; the best one per product is used and every score is shown. `manage.py evaluate_forecasting` measures them (results in the AI Service README: ML best on the demo company, 103.6 % vs 107.5 %; on generated data last with 90 days of history, best with 180 days).
- Lead time is measured from approval→receipt events per supplier (fallback: CRM setting, then 7 days, flagged).
- Reorder point and quantity at a 95 % service level, with every number shown; the user edits, selects and confirms; the frontend creates **draft** purchase orders through the Purchases API, which keeps approval rules and the audit trail.
- The AI Service never writes to another service and reads Catalog/Inventory/CRM with the caller's token.

**Not built, by decision (`docs/PFA_PLAN.md`):** a chat assistant, anomaly detection, churn. `docs/AI_ROADMAP.md` and `docs/AI_ARCHITECTURE.md` are the earlier design notes (they proposed FastAPI; the service was built with Django like the other nine, so it reuses authentication, eventing and OpenAPI).

Document OCR (Tesseract) is the second AI feature: invoice fields and lines are suggested with evidence and confidence, a person reviews them, and the draft supplier invoice is matched to the order and receipts. Method and measured accuracy: `services/document-service/README.md`.

## 9. Production deployment reference

Guide: `docs/DEPLOYMENT.md` (single server, written 2026-12-06): Caddy TLS proxy serving the frontend build, updates, nightly `pg_dump` of the 10 databases plus the documents volume, and restore. It has only been run locally. Its section 6 lists what real use still needs and has not been configured or tested: Django HTTPS settings, one PostgreSQL role per service, a restore drill, a load test, log retention, upload scanning and 2FA. `docs/MICROSERVICES_MIGRATION_RUNBOOK.md` covers importing data from the legacy database.

## 10. Other documentation

| Document | Content |
|---|---|
| `docs/architecture/MICROSERVICES_ARCHITECTURE.md` | Target ownership, communication rules, migration order |
| `services/*/README.md` | Per-service contracts |
| `services/eventing/README.md` | Outbox/Inbox/Saga contract |
| `docs/AI_ROADMAP.md`, `docs/AI_ARCHITECTURE.md` | AI scope |
| `docs/PFA_PLAN.md` | Decisions (keep / remove / out of scope) and the phased plan to finish the PFA |
| `README.md` | Repository landing page: what it is, architecture, how to run it |
| `scripts/demo/README.md` | Demo data reset and reseed |
| `frontend/README.md` | Frontend structure, permissions, pages, quality checks |
| `http://localhost:8080/api/docs/` | Generated API reference of all services (replaces the old hand-written API map) |

## 11. Development rules

- Work on feature branches with small commits; never merge, push or deploy without the owner's approval.
- Keep implemented, pending verification and planned work clearly separated; never claim a test passed without its output.
- Every change updates this document and adds a change-log entry.

## Appendix A — Legacy monolith history

Kept for traceability. These results describe the root Django monolith, not the extracted services. The monolith code was removed on 2026-12-05 and is available at git tag `legacy-monolith-final` (`git checkout legacy-monolith-final`).

### A.1 Integrity audit (monolith)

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

### A.2 Security and tenant-isolation review (static code review, 2026-12-03)

Reviewed the current branch's account/permission layer and the request paths for Catalogue, Inventory, CRM, Sales/invoicing, Purchases/returns, Reports/exports, and Audit events.

#### Controls confirmed in the reviewed code

- Authenticated tenant context is taken from `request.user.company_id`; create endpoints for users, catalogue records, warehouses, CRM records, Sales orders, and Purchase orders do not accept tenant ownership from the request body.
- List and detail querysets for the reviewed business resources are filtered by the authenticated company. Sales order lifecycle, invoice creation, invoice payment, purchase receipt, supplier return, return approval/cancellation, and invoice PDF lookups also include company ownership in their database queries.
- Cross-database reference validation checks company ownership for the customer/supplier/product/warehouse records used by the reviewed workflows. Inventory stock services validate warehouse ownership and product ownership before changing balances.
- Report aggregates, Excel exports, and audit-event queries are company-scoped. Dashboard access requires all three report permissions; export endpoints require their specific permission.
- Permission checks fail closed when a view has no configured permission code. The permission sync command does not silently grant role permissions.
- Excel export text is escaped when it begins with formula-triggering characters.

#### Important boundaries / remaining security work

- This is a static review of the current branch, not a penetration test or proof against every possible tenant leak. No obvious cross-tenant object-lookup bypass was identified in the reviewed request paths.
- Tenant isolation is enforced in application querysets and service validation; PostgreSQL row-level security is not configured. Direct database access, future unscoped ORM queries, and background jobs must preserve the same tenant boundary.
- Two-company regression tests now cover the committed Inventory transfer/count/list actions, all three Excel exports, Sales invoice PDF/payment isolation, and nested Purchases receipt/return actions. These passed in the owner's 230-test full-suite run before the newest permission/settings changes; rerun after those changes.
- Role and permission definitions are global catalogue records; effective authorization is based on the roles assigned to the authenticated user. Any future role-management API must not permit self-escalation or cross-company assignment.
- Production startup now requires HTTPS redirect, secure cookies, HSTS, explicit non-wildcard allowed hosts, a strong secret, six distinct database names, and alias-specific database credentials. Local development retains safe HTTP-friendly defaults. Follow `docs/DEPLOYMENT_SECURITY.md` (removed 2026-12-06, in git history); live TLS/proxy behavior, PostgreSQL role grants, and backup/restore still require infrastructure verification.

**Review result:** no confirmed tenant-isolation vulnerability was found in the inspected endpoints. Treat the controls above as static code-review findings, not a penetration test. The production infrastructure checks and restore drill remain release gates.

#### Two-company regression coverage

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

### A.3 Local verification status (monolith)

#### Latest verification confirmed by the project owner on 2026-12-03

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

### A.4 GitHub review checkpoint (historical)

- Repository: `ssaifedden/StockFlowAI`
- Working branch: `fix/multidb-router-unsaved-relations`
- Pull request: #2, against `feat/sales-inventory-integration`
- PR remains **open and Draft**. Do not merge until the latest tests and final review are complete and the project owner explicitly approves merging.
- The branch includes router hardening, permission catalogue updates, catalogue/inventory/sales/purchases validation, purchase receipt/return lifecycle work, the integrity audit command, and Sales lifecycle recovery fixes.

## 12. Change log

Newest first. Each entry: what changed, why, how it was verified.

### 2026-12-06 — Second demo company and full live test
**What**
- `seed_demo_company --profile atlas` and `seed_demo.py --profile atlas`: a second fictional company, **Atlas Hygiène & Emballage SARL** (Tangier; 16 products `AH-…`, 8 customers, 4 suppliers, 3 warehouses, its own ADMIN/MANAGER/EMPLOYEE in `test-users-credentials-atlas.txt`, gitignored), filled with 90 days of activity through the API next to Zellige Tech.
- Seeder: company-specific details moved into profiles; re-dating now touches only the seeded company (`Company`/`User` dates, invoice due dates of this run), so seeding one company leaves the other intact.
- AI story: `STORY_ORDERS`, a large order received today (school computer room for Zellige; hotel reopening and a wedding for Atlas), so the AI page shows real stock-out risks and proposals. `--story-only` adds them to an already seeded company.
- `frontend/e2e/full-tour.spec.ts`: each role signs in, the menu shows exactly its permitted pages, every page opens with no error and no failed API call (screenshots in `test-results/tour/`), sign out, old token refused (401); tenant isolation by probing product ids (404 for other companies); AI proposal → draft PO → submit → approve → receive → stock up. Shared helpers in `e2e/helpers.ts` (waits when login is rate-limited).
- Login: HTTP 429 now shows a translated "Too many attempts. Try again in N seconds." (from `Retry-After`) instead of DRF's English text.

**Verified** — auth 54 tests; frontend 71 tests, typecheck, prettier, build; Playwright 6/6 on Atlas and 6/6 on Zellige. AI after the story orders: Atlas 1 high + 2 medium risks (3 lines, MAD 20,707), Zellige 1 high + 3 medium (4 lines, MAD 165,620).

**Note** — the dashboard's "collected" counts payments against invoices issued in the same period, so it is low for customers paying at 30–60 days; this is by design (documented in the Reporting API).

### 2026-12-06 — Machine-learning forecasting model
**What**
- `services/ai-service/ai/ml.py`: global `GradientBoostingRegressor` (scikit-learn) trained per company on every product; features divided by the product's 28-day mean; target = mean daily demand of week 1–4 ahead; cached on the exact data (LRU 16).
- `ai/forecasting.py`: the ML model competes in the same 28-day backtest (trained without the holdout) and is used when it wins. `MODEL_VERSION` `replenishment-1.1`; responses gain `ml_model` (availability, products, samples, feature importance). numpy and scikit-learn added.
- `manage.py evaluate_forecasting` (`--company`, `--synthetic --days N --seeds N`): WAPE table per model, how often each is chosen, top features.
- Frontend: model name and a sentence with the top 3 features under the models table of the forecast panel (EN/FR/AR); `topFeatures` test.

**Why** — the forecasting used only statistical models; the PFA asks for an app with AI, so a trained model is now part of it, measured honestly against the others.

**Verified** — ai-service tests OK, schema validates; frontend typecheck, prettier, 70 tests, build OK. Live: trained on 25 products / 4243 samples, chosen for 7 of 25 products; the forecast endpoint returns the 4 scores.

**Limits** — on generated data with 90 days of history the statistical models are slightly better (32–35 % vs 35.7 %); with 180 days the ML model is best (38.9 %). Retrained on request (cached), not on a schedule.

### 2026-12-06 — Phase 6: alerts, monitoring, deployment guide (last phase)
- **Alerts** (contract `docs/ALERTS_API.md`). Each service reports alerts on its own data at `GET /api/<svc>/alerts/`:
  - **Inventory:** `OUT_OF_STOCK`, `LOW_STOCK`.
  - **Sales:** `OVERDUE_INVOICE` (HIGH after 30 days).
  - **Purchases:** `SUPPLIER_INVOICE_TO_REVIEW` (MEDIUM after 7 days).
  - **Sales and purchases sagas:** `FAILED_SAGA`, and `STUCK_SAGA` (in RETRY after 3 attempts, or no progress for 15 minutes). These are shown only to users with `MANAGE_SALES` or `MANAGE_PURCHASES`.
  - The shape, the sort order and the saga checks are shared in `stockflow_common/alerts.py`.
  - The internal routes `/api/<svc>/internal/alerts/` use the service secret. The gateway now also blocks `/api/sales/internal/` and `/api/purchases/internal/`, which did not exist before.
- **Frontend.** A bell in the header and an "Alerts" card on the dashboard, in English, French and Arabic, with RTL support.
  - A user only queries the services their permissions allow. One service being down does not hide the others.
  - Dismissed alerts are remembered per user, and an alert that comes back after being solved shows again.
- **E-mail digest.** `alert-digest-worker` (Auth image) runs `send_alert_digest --loop`.
  - It reads the internal routes and sends one e-mail per company, in French, to active ADMIN and MANAGER users.
  - Product and supplier names come from the Catalog and CRM snapshots.
  - It sends only when some alert is new, or once every 24 h as a reminder; `AlertDigest` remembers what was sent.
  - A service that is down is reported in the e-mail. `--dry-run`, `--force` and `--company` exist for manual runs.
  - Mailpit (`127.0.0.1:8025`) catches the e-mails locally; in production `EMAIL_*` points to a real relay.
- **Monitoring.** `stockflow_common/metrics.py`, with prometheus_client in multiprocess mode for the 3 gunicorn workers.
  - Requests, 5xx errors and latency per URL pattern.
  - Outbox backlog and dead letters, and saga counts by status, read when Prometheus scrapes.
  - `/metrics` is reachable only on the Docker network; the gateway returns 404 for it.
  - Optional overlay `infra/docker-compose.monitoring.yml` (Prometheus v3.5, Grafana 12.1, on 127.0.0.1 only) with a provisioned "StockFlowAI overview" dashboard of 17 panels, including RabbitMQ queues. See `infra/monitoring/README.md`.
  - New `.env` variable: `GRAFANA_ADMIN_PASSWORD`.
- **Deployment guide.** `docs/DEPLOYMENT.md` covers a single server, a Caddy TLS proxy serving the frontend build, updates, nightly `pg_dump` of the 10 databases plus the documents volume, and restore. It ends with an honest checklist of what is not done: Django HTTPS settings, one PostgreSQL role per service, a restore drill, a load test, log retention, upload scanning, and 2FA.
- **Demo seeder.** It retries a request when Docker Desktop on Windows resets the connection before it reaches the gateway. nginx logged nothing for those requests, so they had no effect. This happened on every reseed with the full stack running.

**Verified:**
- **Service tests:** ai 43, audit 36, auth 53, catalog 54, crm 52, documents 51, inventory 71, purchases 46, reporting 49, sales 39 (494 in total), all OK. The new tests cover alert rules, permissions, tenant scoping, internal routes, the digest (recipients, names, HTML escaping, nothing-new, reminder, service down, dry run) and the metrics.
- **Swagger:** valid with no warnings on all 10 services.
- **Frontend:** `tsc`, 69 tests, Prettier, build and Playwright E2E all pass.
- **Live checks after a full reseed:**
  - the manager sees 2 LOW_STOCK and 3 OVERDUE_INVOICE alerts;
  - the internal routes return 404 through the gateway;
  - the digest e-mail arrived in Mailpit with 5 alerts and real names, and a second run sent nothing;
  - Prometheus has 12/12 targets up;
  - the Grafana dashboard loads with the password from `.env`;
  - the bell shows the alerts in French in the browser.

### 2026-12-06 — Phase 5 (part 3): complete API documentation (Swagger)
- **Before:** 72 API endpoints had no documented request or response body. They were `APIView`s, which drf-spectacular cannot read; the worst were purchases (12) and reporting (9). Some endpoints also showed the wrong body, for example sales confirm/cancel and inventory transfers/counts showed the list serializer.
- **Now every endpoint of the ten services documents:**
  - its real request and response bodies, with `@extend_schema` and schema-only `…RequestSerializer` / `…ResponseSerializer` classes;
  - its query filters (dates, status, warehouse, product, `period`, `limit`, `horizon_days`…);
  - its 200/201/202/204/409 variants;
  - file responses (invoice PDF, documents, Excel exports) and multipart upload;
  - a one-line summary.
- **No runtime change:** only annotations were added. In purchases, `ReviewedInvoiceLineSerializer` moved to `serializers.py`, and the draft's `status` is declared as a read-only string (same output).
- **Known simplifications:**
  - a few status fields list their values in the description, because spectacular gives enum-name clashes without `ENUM_NAME_OVERRIDES`;
  - CRM lists show only the paged shape, and the description says a plain list comes back without `page`/`page_size`;
  - generic 400 errors are an object keyed by field.
- **CI:** new step `spectacular --validate --fail-on-warn` for every service, so an undocumented endpoint fails the build.

**Verified** — all ten services: schema valid with 0 errors and 0 warnings; tests ai 34, audit 27, auth 37, catalog 45, crm 43, documents 42, inventory 59, purchases 33, reporting 40, sales 26 (386 in total), all OK. Playwright E2E passed. `/api/docs/` answers 200 through the gateway.

### 2026-12-06 — Phase 5 (part 2): API tests, end-to-end test, two bugs fixed
- **New API tests:**
  - **Catalog (29):** permissions, categories, products, SKU rules, soft delete, tenant isolation, audit outbox, internal endpoints.
  - **CRM (28):** customers and suppliers, validation, search, soft delete, tenant isolation, audit outbox, internal snapshots, paging.
  - **Inventory (44):** warehouses and their single default, balances, movements and low stock, stock in, out and adjustment, stock-out-many, transfers, counts, idempotency with no partial writes, outbox events, tenant isolation, permissions.
- **End-to-end test (Playwright, `frontend/e2e/`):** sign in → draft sales order → confirm (stock saga) → invoice → payment. It then waits until the dashboard counts the new invoice and payment, which come from Reporting through RabbitMQ events. It runs in about 20 s. CI now seeds the demo company and runs it after the service tests, and uploads the trace when it fails. `npm run test:e2e`; see `frontend/e2e/README.md`.
- **Bug fixed (found by the E2E test): "New sales order" was always disabled, and the Customers/Suppliers page was empty.** Both screens asked CRM for a page (`?page_size=`) and read `results`, but CRM always answered with a plain list. The fix is `stockflow_common.pagination.OptionalPageNumberPagination`: with `?page`/`?page_size` the answer is `{count, next, previous, results}`, without them it stays a list, so the screens that read the whole list (Purchases, Documents) keep working.
- **Bug fixed (found by the catalog tests):** creating a category with a name that already exists in the company returned 500, an `IntegrityError` that also broke the audit write. `CategorySerializer.validate_name` now returns 400, ignoring case and surrounding spaces.
- The demo seeder passes `--env-file` only when `.env` exists, so CI can run it with plain environment variables. Playwright output folders are git-ignored. `npm run typecheck` and `format:check` also cover `e2e/` and the config files.

**Verified** — catalog 45, crm 43 and inventory 59 tests in each service's full suite, all OK (the shared `stockflow_common` tests are included). The Playwright test passed twice in a row against the seeded stack.

### 2026-12-06 — Phase 5 (part 1): shared authentication with introspection cache
- **`stockflow_common.authentication`** replaces nine copies of `authentication.py` (written in four different styles, with two different error messages). Every service except Auth now points `DEFAULT_AUTHENTICATION_CLASSES` to it.
- **Introspection cache:** before, each API request made one extra HTTP call to Auth, so a page firing ten requests cost ten calls. Active answers are now reused for `AUTH_INTROSPECTION_CACHE_SECONDS` (default 30, 0 = off). Tokens are kept only as SHA-256 hashes, at most 5,000 per process; rejected tokens are never cached. Trade-off, documented in `services/common/README.md`: after a logout, a new sign-in or a role change, another service may accept the old answer for up to 30 s.
- **401 instead of 403 for a missing, expired or replaced token.** The services did not send `WWW-Authenticate`, so DRF answered 403 and the frontend never signed the user out. Now it gets 401 and returns to the login page. The message is the same everywhere ("Invalid or inactive token."), the one the demo seeder relies on.
- **`stockflow_common.permissions`** (`HasRequiredPermission`, `RolePermissionRequiredMixin`) replaces seven copies of `permissions.py`; views import it directly. Auth keeps its own database-backed check.
- **Fix found on the way:** four document-service tests failed in Compose since phase 4 made Tesseract the default. They test the workflow, not OCR, and now pin the mock provider.

**Verified** — 11 new tests in `stockflow_common` (cache hit, expiry, disabled, rejected token not cached, Auth down → 503, bounded hashed cache, permission rules), which run inside every service: ai 34, audit 27, auth 37, catalog 16, crm 16, documents 42, inventory 17, purchases 33, reporting 40, sales 26, all OK. Through the gateway: 200 with a valid token on every service, 401 with an invalid one.

### 2026-12-06 — Phase 4: invoice OCR end to end
- **Extraction (`documents/extraction_providers.py`):** besides supplier ICE, number, date and total, Tesseract now reads the purchase-order reference, total HT, VAT, currency and every invoice line (`line_items`: SKU, description, quantity, unit price, line total). Amounts in `1 234,50`, `1.234,50` and `1234.50` are normalised; common OCR spacing errors (`BC- 2026`, `1450. 00`, `Totai`) are repaired first. Scans and photos are converted to greyscale, upscaled and de-speckled. The buyer's own ICE (read from Auth) is excluded, so the supplier's ICE is chosen even when both are printed. Values remain suggestions that a person reviews.
- **Measured accuracy:** new command `python manage.py evaluate_invoice_ocr --count 30 --scan` generates invoices with known answers (3 fonts, 3 number formats, buyer ICE before or after the supplier's). Result on 30 invoices: digital PDF 100 % of fields exact; simulated office scan 93 % (invoice lines 70 %, order reference 87 %). Table in `services/document-service/README.md`.
- **Tesseract is the default in Compose** (`DOCUMENT_EXTRACTION_PROVIDER`, `.env.example`); `mock` stays the code default outside Compose.
- **Purchases:** `POST /purchases/supplier-invoice-drafts/from-document/` accepts the reviewed `order_reference` and `lines`. It links the draft to the purchase order of the same company and supplier (approved or later), creates the invoice lines, maps each SKU to the order line (VAT rate taken from it) and returns `lines_created` and `lines_matched_to_order`. Three-way match then works with no manual typing.
- **Frontend:** the document review panel shows order reference, HT and VAT, a confidence pill on every field and an editable table of invoice lines (accept, correct, reject; totals recomputed; checks "lines = HT" and "HT + VAT = TTC"). Creating the draft sends the order reference and lines and reports how many lines were matched. The purchases match view shows quantity, price and VAT per line with the signed difference highlighted.
- **Demo seed:** supplier invoices use French number format, about a quarter bill the first line 3 % above the order price, and every uploaded invoice is sent to OCR.

**Verified** — document-service 27 tests, purchases-service 18 tests; frontend `tsc`, 47 tests, Prettier, build. After a full reseed with Tesseract: 20 supplier invoices processed, all 20 with every field found. Through the gateway, two invoices were reviewed and turned into drafts: each was linked to its purchase order with all lines matched (2/2 and 6/6); the first matched exactly, the second was flagged VARIANCE on the line billed at 1,493.50 instead of 1,450.00.

### 2026-12-06 — Phase 3: AI Service (explainable replenishment)
- **New `services/ai-service`** (Django, own database `stockflow_ai`, gateway `/api/ai/`, worker `ai-event-consumer`). Event-fed projections: customer demand from sales stock movements, purchase lines still on order with last supplier and cost, approval→receipt samples (measured lead times). Catalog, Inventory and CRM are read with the caller's token. Method, formulas and endpoints: `services/ai-service/README.md`; summary in section 8.
- `GET /api/ai/replenishment/` (per product: stock, demand, days of stock, lead time and its source, safety stock, reorder point, suggested quantity and value, supplier, model, WAPE, reasons) and `GET /api/ai/forecast/<id>/` (history, forecast with 80 % band, every model's score). Permission `VIEW_STOCK`.
- Three models (moving average, weekly exponential smoothing with weekday profile, Croston-SBA), backtested on the last 28 days with WAPE on weekly totals; reorder point and order-up-to level at 95 % service level.
- **Reporting:** `GET /api/reports/internal/facts/` (service secret) so a service that starts late can replay the history; `backfill_ai_from_reporting` uses it through the shared Inbox (idempotent). It runs before the AI consumer starts.
- **Frontend:** page `/ai` "AI insights" (KPIs, filters, table with risk badges and lead-time source, forecast panel with chart and model scores, plain-language explanation). Users with `MANAGE_PURCHASES` edit quantities and create **draft** purchase orders, one per supplier (`BC-IA-…`), through the Purchases API. Stock-risk card on the dashboard. Strings in `locales/pages/ai.ts` (EN/FR/AR).
- **Gateway:** every `/internal/` prefix now returns 404 (`auth`, `documents`, `reports`, `ai` were added; before, only `/api/auth/internal/introspect/` was blocked for Auth, and Documents' internal snapshot was reachable, though protected by the service secret).
- **CI:** the AI service is built, checked and tested with the others; the gateway check had a literal `\n` that skipped `/api/audit/events/`, fixed; new checks for `/api/ai/replenishment/` and the hidden internal routes.
- **Demo seed:** the last EuroTech orders are skipped so the AI page has something to flag; AI projections are re-dated with the other services.
- Compose v5 asks for extra rights to build with bake; images were built with `docker build -f services/<svc>/Dockerfile -t infra-<svc> .` and started with `up --no-build`.

**Verified** — ai-service 19 tests (synthetic series with known answers, reorder formulas, handlers, Inbox de-duplication, tenant isolation, permissions), reporting tests, `makemigrations --check` clean; frontend `tsc`, 30 tests, Prettier, build. After a full reseed through the gateway: 25 products planned, every lead time measured from receipts (2–10 days), models chosen: 10 moving average, 8 Croston-SBA, 7 weekly smoothing; one product flagged MEDIUM (EuroTech, 9 units proposed, 8,010 MAD). Median weekly WAPE is about 100 %: 90 days of sparse demand per product is little history, and the page shows this score next to every forecast. Pages checked by the owner in the browser.

### 2026-12-06 — Phase 2 (part 2): shared UI pieces
- `components/ConfirmDialog.tsx`: `ConfirmProvider` (mounted in `main.tsx`) and `useConfirm()`. An in-app, translated, RTL-aware confirmation dialog (focus on the confirm button, Escape cancels, red button for destructive actions) replaces all 8 `window.confirm` calls (archive product/customer/supplier/warehouse, confirm/cancel sales order, cancel purchase order, cancel supplier return).
- `components/StatusBadge.tsx`: one colour per business status for the whole app (`toneForStatus`: success, warning, danger, info, neutral; unknown statuses are neutral). Replaces 15 hand-written badges on 10 pages, so the same status has the same colour everywhere.
- `components/EmptyState.tsx`: icon, title, optional hint and action; used where lists only showed a line of text (Inventory balances and movements, transfers, stock counts). Pages that already had a full empty state keep it.
- New keys `common.confirm`, `common.confirmTitle`. Tests: `StatusBadge.test.tsx`, `ConfirmDialog.test.tsx` (confirm, cancel, Escape).
- Pagination is left as it is: only the Contacts and Audit APIs page their results; the other lists return the company's full list.

**Verified** — `tsc -b` clean, 21 tests (4 new), Prettier and production build OK; no `window.confirm` left.

### 2026-12-06 — Phase 2 (part 1): every page translated
- The 10 remaining pages are translated into English, French and Arabic: Products, Inventory, Stock operations, Warehouses, Customers/Suppliers, Sales, Purchases, Supplier returns, Documents, Reports. With the Invoices page done in phase 1, no page shows hard-coded English any more.
- Page strings live in one module per page, `frontend/src/locales/pages/<page>.ts` (`<page>En` plus `Record<keyof …, string>` for fr and ar, keys prefixed by the page), spread into `en.ts`, `fr.ts` and `ar.ts`. TypeScript still fails the build if a language misses a key. 667 new keys.
- Statuses, movement types, document types and extraction fields shown to users are translated; values sent to the API are unchanged (status filters now carry an explicit `value`).
- Money, quantities and dates on these pages go through `lib/format.ts`, so they follow the language. Physical Tailwind classes replaced by logical ones (`ms-`, `text-start`, `border-s`…) for RTL.
- Small fixes found on the way: a literal `\n` shown in the product VAT field, a missing header cell in the supplier invoice drafts table, a table loop variable named `t` that hid the translate function, an unlabelled counted-quantity input in the stock count dialog.
- `frontend/.gitattributes` keeps LF line endings on Windows checkouts, so Prettier and git agree.
- Left as data, not translated: match reasons returned by the Purchases API, product/customer data, codes such as SKU, ICE, PDF.

**Verified** — `tsc -b` clean, 17 tests, Prettier and production build OK; grep finds no English JSX text or placeholder/title/aria-label left on the 10 pages.

### 2026-12-06 — One branch: `main`
- Local `main` fast-forwarded to the finished work (`6a074f7`); local `feat/retire-monolith` deleted. The repository now has a single branch.
- Before any deletion, every branch and tag was saved to `C:/Users/user/StockFlowAI-backup/all-branches-2026-12-06.bundle` (31 refs; restore one with `git fetch <bundle> <branch>:<branch>`).
- `frontend/.vite/` (Vite cache) added to `.gitignore`.
- GitHub: `main` fast-forwarded to `95f75f0` and the 24 old remote branches deleted, with the owner's approval. GitHub now has only `main`.

**Verified** — `git merge-base --is-ancestor origin/main HEAD` true (fast-forward, no history rewritten); no `.env` or credential file in the history being pushed; `git bundle verify` OK.

### 2026-12-06 — Phase 1: VAT on sales invoices, company profile, users page; local cleanup
**What**
- **Sales VAT:** invoice lines store `tax_rate`/`tax_amount` (migration `sales.0004`), computed from the catalogue rate after spreading the order discount; invoice totals are now HT / TVA / TTC and payments settle the TTC. `sales.invoice.issued` events carry the VAT per line. 3 tests.
- **Invoice PDF:** shows the real company (it printed "Votre entreprise" before because no company was passed), its legal identifiers, a VAT column and VAT per rate; the "VAT not computed" disclaimer is gone.
- **Company profile:** new fields IF, RC, TP, bank details, payment terms (migration `accounts.0002`); `GET/PATCH /api/auth/company/` (`MANAGE_COMPANY`, new permission; ADMIN only in the demo roles) and an internal read route for services. ICE validated as 15 digits. 4 tests. The demo company is filled in.
- **Frontend:** new Users page (`/users`, `MANAGE_USERS`): role cards, list, role change, deactivate/reactivate, create with temporary password. Company profile card on Settings (read-only without `MANAGE_COMPANY`). Invoices page rewritten: VAT column, VAT per rate, HT/TTC labels, and fully translated (EN/FR/AR) — the first of the 11 pages of phase 2. 114 new translation keys.
- **Local cleanup:** removed 3 old git worktrees (monolith-era test copies), 12 local branches already contained in this branch, the monolith `.venv` (105 MB) and build leftovers. Remote branches on GitHub were not touched.

**Verified** — auth 26 tests, sales 15 tests OK; `makemigrations --check` clean; frontend typecheck, 17 tests, Prettier and build OK. Demo data reseeded (121 invoiced sales orders, 1 void invoice, 96 payments, 24 approved purchase orders, 22 receipts, 36 documents). Through the gateway: all 121 invoices satisfy TTC = HT − discount + VAT and VAT = sum of the per-rate breakdown (10 carry a discount); `/api/auth/company/` returns the legal details; the invoice PDF shows the company name, ICE, IF, the VAT rows and TOTAL TTC; the 30-day dashboard reports 972,621.61 MAD invoiced = 817,317 HT − 6,799 discount + 162,103.61 VAT.

### 2026-12-06 — Project review, decisions and plan; documentation cleanup
**What**
- Reviewed the whole repository and compared with Odoo, ERPNext, InvenTree and small-business replenishment tools. Decisions and the phased plan are in the new `docs/PFA_PLAN.md`.
- Findings worth fixing first: sales invoices carry no VAT (`tax_total` is always 0 although products have 20 %); no users page although the API exists; 11 of 16 pages English-only; OCR is coded (Tesseract) but `mock` by default; catalog, crm and inventory have 1–2 tests each.
- Added a root `README.md` (the repository had none).
- Removed 7 outdated or overlapping documents (product vision, project study, execution backlog, frontend API map, frontend integration test plan, document intelligence evaluation, monolith deployment runbook) and the empty Postman workspace stubs. Links updated.

**Verified** — no remaining links to removed files (grep); documentation only, no code change.

### 2026-12-06 — Fresh demo data and four bugs found by it (branch `feat/retire-monolith`)
**What**
- All old data deleted (`docker compose down -v`: every service database, documents and archives). The duplicated test companies/accounts are gone.
- New `seed_demo_company` (auth-service) replaces `seed_test_users`: one fictional company and 3 accounts with least-privilege roles (ADMIN all; MANAGER all except users, invoice voiding and audit; EMPLOYEE warehouse and sales desk). Re-runs create no duplicates; `--reset-passwords` rotates. 4 tests.
- New `scripts/demo/seed_demo.py` (+ README): creates 3 warehouses, 7 categories, 25 products, 10 customers, 4 suppliers and replays 90 days through the real APIs as the three users (purchase orders, approvals, receipts, a supplier return, sales orders confirmed by the saga, invoices, payments with deposits and late payers, a voided invoice, transfers, a cycle count, supplier-invoice/delivery-note/bank-statement PDFs). A generic step then re-dates the rows each action wrote to its simulated business date in all 9 services.
- Removed the old Atlas Tech tooling: `seed-atlas-tech.ps1`, its JSON fixture, the six `seed_demo_data` commands (they wrote rows directly, skipping events and sagas) and the `/app/demo` mounts.
- **Bug fixes found by the seeding:**
  - Inventory `stock_out_many` still used the monolith database alias `using("inventory")` → every sales-order confirmation failed with HTTP 500. Removed; regression test added.
  - Sales and Purchases sent `Decimal` quantities to Inventory with plain `json.dumps` → saga error "Decimal is not JSON serializable". Internal calls now use `DjangoJSONEncoder`; regression test added.
  - Goods-receipt responses lacked `goods_receipt_item_id`, which the Supplier returns page needs to build a return. Added.
  - **Platform-wide:** the Auth service's internal token introspection endpoint inherited the anonymous throttle (30 requests/hour). Every API request of every service is introspected, so after a few dozen requests services answered 503 "Authentication service is unavailable". The endpoint (protected by the shared service secret) is no longer throttled; regression test added.
- Auth service runs gunicorn with `--threads 4`, since every request of every service goes through it. Known gap: introspection results are not cached.

**Verified** — tests: auth 22, inventory 6, sales 12, purchases 20 OK. Full reseed on an empty stack (≈12 min): 25 products, 3 warehouses / 51 stock balances (3 below minimum), 10 customers, 4 suppliers, 26 purchase orders, 21 goods receipts, 1 supplier return, 113 sales orders, 108 invoices (74 paid, 9 partially paid, 24 open, 1 void) issued 2026-09-08 → 2026-12-04, 93 payments, 6 transfers, 1 cycle count, 37 documents. Dashboard (last 30 days): 37 invoices, 857 727 MAD invoiced, 395 597 MAD collected, revenue on 22 days; every service re-dated (audit 1 286 rows, reporting 1 312).

### 2026-12-05 — Monolith retired: 100% microservices (branch `feat/retire-monolith`)
**What**
- Tagged `legacy-monolith-final`, then deleted the root Django project (`accounts`, `auditlog`, `catalog`, `config`, `crm`, `healthcheck`, `inventory`, `purchases`, `reports`, `sales`, `manage.py`, `requirements.txt`, 126 files) and its CI workflow `django-tests.yml`. `.env.example` lost the monolith variables and now documents the optional `LEGACY_*` import settings.
- Gateway: removed the `legacy_monolith` upstream and the `/api/` fallback (unknown routes → JSON 404); added `/api/docs/` (Swagger UI, assets vendored at image build, no CDN); switched to Docker DNS runtime resolution — before this, a recreated container could receive another service's old IP and requests were silently sent to the wrong service (seen with audit-service during this work).
- New shared app `services/common/stockflow_common` in all 9 services: `GET /api/<prefix>/health/` readiness (database check, 503 when down) and `GET /api/<prefix>/schema/` (drf-spectacular, token auth scheme, `/internal/` and probe routes hidden). 4 shared tests run in every service.
- CI: checks readiness and schema of every service, `/api/docs/`, and that unknown `/api/` paths return 404.
- Docs: architecture (migration complete), services README, infra README (no more "monolith on port 8000"), migration runbook (imports from the legacy DB still possible), deployment runbook flagged as monolith-era.
- Frontend: Chinese UI language removed at the owner's request (English, French, Arabic remain).
- Local data: re-ran `seed_test_users`, which grants the test ADMIN the document permissions added after it was first seeded (Documents page answered 403 before).

**Verified** — whole stack rebuilt and healthy; `check` and `makemigrations --check` clean on all 9 services; tests: audit 16, auth 19, catalog 5, crm 5, inventory 5, sales 11, purchases 20, reporting 27, documents 27 — all OK. Through the gateway: all 9 readiness probes 200, all 9 schemas valid with only `/api/` paths, `/api/docs/` 200, unknown route 404; logged-in admin gets 200 on products, customers, stock balances, sales orders, invoices, purchase orders, dashboard, documents and audit; routing still correct after force-recreating audit-service without restarting the gateway.

### 2026-12-05 — Dashboard chart and full translation system
**What**
- Revenue chart rebuilt with Recharts (`features/dashboard/RevenueChart.tsx`): the API returns only days with invoices, so a single day used to fill the whole width; the 30-day window is now filled with zeros, with date axis, amount axis, tooltip, legend, invoiced bars and a collected line. Mirrored in Arabic.
- New typed i18n: `src/locales/{en,fr,ar,zh}.ts`, `t(key, vars)` with `{placeholders}`; TypeScript fails the build if a language misses a key. Numbers, money and dates follow the UI language (`en-GB`, `fr-MA`, `ar-MA`, `zh-CN`). API error messages are translated too.
- Fully translated: layout and menu, login, session check, permission guard, dashboard, audit trail, settings, help, error messages. Login page RTL fixes.
- **Not yet translated (done 2026-12-06, see phase 2 entry):** content of Products, Inventory, Stock operations, Warehouses, Customers/Suppliers, Sales, Invoices, Purchases, Supplier returns, Documents and Reports pages (next step).

**Verified** — typecheck, 17/17 Vitest tests (new: placeholders identical in every language), production build.

### 2026-12-05 — Cleanup and frontend pass (branch `chore/cleanup-and-frontend`)
**Removed (obsolete)**
- `docs/architecture.md`, `docs/api-reference.md`, `docs/security-api-review.md`: described the monolith only and were superseded by this document, `docs/architecture/MICROSERVICES_ARCHITECTURE.md` and the service READMEs (`api-reference.md` also listed a non-existent `/api/auth/protected/`).
- Local junk: empty `db.sqlite3` (the project uses PostgreSQL) and all `__pycache__` folders (both already git-ignored).
- Frontend CI triggers on ~10 stale feature branches replaced by `main`, `integration/stockflow-v1`, `feat/**`, `chore/**`, limited to `frontend/**` changes; `npm install` → `npm ci` and `package-lock.json` committed for reproducible builds.
- The root monolith is **kept** on purpose: it is still the gateway fallback (removal is roadmap item 7.1).

**Backend**
- `GET /api/auth/me/` now also returns `permissions` (shared `user_permission_codes()` helper, also used by introspection). New test; auth suite 15/15.

**Frontend**
- Permission-aware navigation: one `navigation` list drives menu and routes; items hidden without the permission, direct URLs show a "no access" screen (`components/RequirePermission.tsx`). Quick actions filtered the same way. UX only; services still enforce.
- New **Audit trail** page (`/audit`) on the Audit Service: filters (service, operation, action, dates), pagination, request id and IP.
- Dashboard moved to `features/dashboard/DashboardPage.tsx`: time-based greeting with the user's name, no report calls without `VIEW_REPORTS`, footnote corrected (it wrongly said "Django API" and "current balances").
- `lib/errors.ts` replaces 10 copy-pasted `errorMessage` functions (messages no longer mention "Django"; field errors are labelled; 401/403/404/5xx/network explained). `lib/format.ts` for money/dates.
- RTL (Arabic) layout fixed: the old CSS selector `.lg\:pl-64` never matched; the layout now uses logical utilities (`start-0`, `ps-64`, `border-e`).
- Removed the non-functional "theme" setting stub. Sidebar menu scrolls on small screens. Role shown under the user name.
- Prettier applied to all of `src` (pages written on single very long lines are now readable), Vitest + Testing Library with 15 tests (errors, formatting, session storage, permission guard). Vitest 5 (Vitest 3 had critical advisories).
- `frontend/README.md` rewritten (it still described Django on port 8000).

**Verified** — `npm run format:check`, `npm run typecheck`, `npm test` (15/15), `npm run build`, `npm audit --audit-level=high` (0 vulnerabilities); auth-service rebuilt and tests 15/15; `/api/auth/me/` through the gateway returns `['ADMIN']` and 24 permissions; Vite dev server serves the app and proxies `/api` to the gateway. Not done: clicking through every page in a real browser.

### 2026-12-05 — Audit Service (branch `feat/audit-service`)
**What**
- New `services/audit-service` (Django + DRF, own PostgreSQL `stockflow_audit`): `AuditEvent` model (append-only), RabbitMQ handler, `GET /api/audit/events/` with company scope, `VIEW_AUDIT_LOGS`, filters (`service`, `action`, `method`, `actor_id`, dates) and offset pagination, `import_legacy_audit` command, 12 tests, README.
- New `services/eventing/audit.py`: `AuditOutboxMiddleware` installed in auth, catalog, crm, inventory, sales, purchases and documents; publishes `audit.<service>.api_mutation` through the existing outbox.
- `eventing/publisher.py` declares queue `stockflow.audit` (binding `audit.#`) so early events are not lost.
- Compose: `audit-db`, `audit-service`, `audit-event-consumer`, plus outbox workers for auth, catalog, crm and documents. Gateway routes `/api/audit/`. `.env.example`, `prepare-microservices-env.ps1` and CI updated (`AUDIT_DB_PASSWORD`, `AUDIT_DJANGO_SECRET_KEY`).
- Fixed a pre-existing purchases test helper that called `view.get()` directly (2 errors) — now uses `as_view()`.
- Rewrote this document around the microservices architecture and added this change log.

**Why** — the monolith `auditlog` app was one of the last reasons to keep the monolith running.

**Verified** — full Compose stack rebuilt and healthy; `makemigrations --check` clean on all 9 services; test suites green: audit 12, auth 14, catalog 1, crm 1, inventory 1, sales 7, purchases 16, reporting 23, documents 23. End-to-end through the gateway: login → `POST /api/catalog/categories/` (201) → event visible in `GET /api/audit/events/` with service `catalog`, actor, request id and IP.

**Limits** — audit write happens after the response (not atomic with the business change, as in the monolith); login itself is not audited (anonymous request); Reporting is read-only and not instrumented.
