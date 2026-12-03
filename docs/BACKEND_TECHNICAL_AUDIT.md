# StockFlowAI Backend Technical Audit

**Review baseline:** `fix/multidb-router-unsaved-relations` at `ec50d75f1de7d50d0ed31e5656a3c06d0c0e6bd9`  
**Review date:** 2026-12-03  
**Scope:** Source-level review of Django settings, database routing, authorization, tenant scoping, inventory services, Sales workflows, Purchases workflows, and audit middleware.

> This is a source inspection, not a penetration test, live infrastructure audit, or independent execution of the test suite. Findings below distinguish verified implementation patterns from work that still needs runtime evidence.

## 1. Architecture snapshot

- The current backend is a **Django modular monolith** with domain-oriented apps and six PostgreSQL aliases: `default`, `catalog`, `inventory`, `crm`, `sales`, and `purchases`.
- The database router assigns business apps to their owning aliases and keeps the audit log on `default`.
- Cross-database references are represented as scalar IDs; Django/PostgreSQL cannot enforce foreign keys across these databases.
- Workflows that span databases therefore use explicit service calls and idempotency/retry patterns. They are not one ACID transaction across all domains.

## 2. Controls verified in source

| Area | Source evidence | Review result |
|---|---|---|
| Database routing | `config/db_routers.py` | Explicit app-to-database routing; unsaved objects resolve to their intended route in relation checks; business tables are excluded from unrelated aliases. |
| Production configuration | `config/settings.py` | Production startup checks require explicit hosts, HTTPS/cookie protections, HSTS, strong secret, six distinct database names, and alias-specific DB credentials. |
| RBAC | `accounts/permissions.py` | Permission checks fail closed when a view has no required permission mapping. |
| Inventory tenant scope | `inventory/views.py` | Warehouse, stock, transfer, and low-stock querysets apply company scope; transfer queryset also scopes both warehouse relations. |
| Sales tenant scope | `sales/views.py` | Sales order and invoice operations constrain records by authenticated company. |
| Purchases tenant scope | `purchases/views.py` | Purchase order, receipt, and return operations use authenticated company scope and row locks for state transitions. |
| Inventory concurrency | `inventory/services.py` | Stock operations use database transactions, row locks, normalized quantities, and idempotency keys/hashes for multi-item operations and transfers. |
| Audit middleware | `auditlog/middleware.py` | Captures authenticated API mutations without storing request/response bodies; audit persistence failures are logged rather than changing the business response. |

## 3. Important architectural risks and release gates

### R1 — Cross-database consistency is a saga, not a distributed transaction
Sales and Purchases can update their own database and invoke Inventory in another database. A process crash or database outage between commits can leave an operation pending or require a retry/reconciliation. Existing idempotency and pending states reduce this risk, but they do not create atomicity across databases.

**Next work:** add failure-injection tests around each cross-database boundary; document recovery procedures; ensure reconciliation commands can safely identify and repair each supported pending state.

### R2 — Audit persistence is best-effort
The middleware deliberately catches audit write errors so an audit database outage does not turn an already-completed business operation into a 500. This improves availability but means an action may succeed without its audit event being persisted.

**Next work:** decide whether high-risk actions need a durable outbox or a separate retryable audit queue; add an operational alert/metric for failed audit writes.

### R3 — No PostgreSQL Row-Level Security evidence
Company filtering is implemented in application querysets and service methods. The reviewed configuration does not establish PostgreSQL Row-Level Security as a second tenant-isolation boundary.

**Next work:** threat-model tenant isolation, review every raw SQL/query path and background task, and consider RLS only with a deliberate connection/session design and migration plan.

### R4 — Cross-database references need explicit integrity monitoring
Product, customer, supplier, user, and company references may be scalar IDs across database boundaries. They cannot be protected by ordinary cross-database foreign keys.

**Next work:** run the existing `audit_multidb_integrity` command at the latest backend head and schedule it operationally; expand coverage for every cross-database reference type as workflows are added.

### R5 — Runtime evidence is still required
Source inspection alone cannot prove PostgreSQL locking behavior under contention, proxy/TLS configuration, backup restore, deployment secrets, or frontend-to-backend integration.

**Next work:** execute concurrency/failure-injection tests on PostgreSQL; validate staging restore and production proxy configuration; verify API schema and frontend CORS/auth flow in the integrated environment.

## 4. CI status

The readiness branch now configures the Django workflow to run for:
- Pull requests targeting `main`, `feat/sales-inventory-integration`, and the stacked base branch `fix/multidb-router-unsaved-relations`.
- Pushes to `fix/multidb-router-unsaved-relations` and `docs/api-ci-release-readiness`.
- Manual `workflow_dispatch`.

GitHub Actions run **#23** for readiness-branch head `0cabeab44536a2cf70217f6c0013eec6f1b0fa2c` completed with conclusion **success**. The backend hardening PR #2 also records full local verification at its latest head: **234/234 tests passed**, no migration drift, and GitHub Actions run **#18 success**. These results validate the recorded commits, not future changes or production infrastructure.

## 5. Prioritized engineering backlog

1. **P0 — Verify the stacked backend PRs:** wait for run #21; inspect PR #2 and PR #3 checks; resolve failures before any merge.
2. **P0 — Multi-database failure tests:** exercise Sales confirmation/cancellation, Purchase receipt/return, and invoice/payment flows with simulated failures between database commits.
3. **P1 — Tenant-isolation audit:** systematically inspect every queryset, object lookup, export, nested serializer, management command, and background task.
4. **P1 — Security audit:** review token lifecycle, password policy, throttling, CORS/CSRF boundaries, secret handling, admin access, and permission provisioning.
5. **P1 — Integrity and observability:** rerun and extend `audit_multidb_integrity`; add alerting for failed audit writes and stuck pending workflows.
6. **P1 — API contract:** generate and validate OpenAPI schema; add contract tests for pagination, filtering, validation errors, permissions, and tenant boundaries.
7. **P2 — Frontend integration:** the frontend has only just been started and is not present in this repository at this review baseline. Integrate it after its source location is available; validate login/token handling, CORS, role-aware navigation, and core ERP workflows.
8. **P2 — AI capabilities:** add AI only after stable business data contracts and permission boundaries exist. Start with read-only explanations/insights; forecasting must be backed by historical data and measurable evaluation.
9. **P2 — Deployment readiness:** staging environment, PostgreSQL least-privilege roles, TLS/proxy verification, backups, restore drill, monitoring, and release rollback procedure.

## 6. Merge policy

- Keep PR #2 and PR #3 open until their checks and review are complete.
- Do not merge to `main` without explicit owner approval.
- Do not label the system production-ready until the infrastructure release gates above have evidence.
