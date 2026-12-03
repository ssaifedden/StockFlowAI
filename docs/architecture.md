# StockFlowAI — Architecture

> Architecture snapshot aligned with the backend at commit `ec50d75f1de7d50d0ed31e5656a3c06d0c0e6bd9`.

## 1. Architectural style

StockFlowAI is a **Django modular monolith with domain-oriented application boundaries and separate PostgreSQL database aliases**. All Django apps currently run in one application process and share one project, URL configuration, deployment unit, and release lifecycle.

This is not yet a distributed microservices system. Separate database aliases provide data ownership boundaries, but do not independently deploy or scale each domain.

## 2. Technology

- Python and Django.
- Django REST Framework for REST APIs.
- PostgreSQL with multiple database aliases.
- Token authentication and role-based permissions.
- drf-spectacular for OpenAPI schema and Swagger UI.
- openpyxl for spreadsheet exports and ReportLab for invoice PDF output.

## 3. Domain and database ownership

| Domain / Django app | Responsibility | Database alias | API prefix |
|---|---|---|---|
| `accounts` | Companies, users, authentication, roles, permissions | `default` | `/api/auth/` |
| `catalog` | Products, categories | `catalog` | `/api/catalog/` |
| `inventory` | Warehouses, balances, movements, transfers, counts | `inventory` | `/api/inventory/` |
| `crm` | Customers and suppliers | `crm` | `/api/crm/` |
| `sales` | Orders, invoices, invoice payments | `sales` | `/api/sales/` |
| `purchases` | Purchase orders, goods receipts, supplier returns | `purchases` | `/api/purchases/` |
| `reports` | Dashboard metrics, reports, Excel exports | Read-only aggregation | `/api/reports/` |
| `auditlog` | Audit events and history | `default` | `/api/audit/` |
| `healthcheck` | Liveness and dependency readiness | Checks configured dependencies | `/api/health/` |

Database routing is implemented in `config/db_routers.py`; URL registration is in `config/urls.py`.

## 4. Data ownership and cross-database references

Each domain owns its records in its configured database. References between domains are represented by scalar identifiers (for example, `company_id`, `product_id`, `customer_id`, and `supplier_id`) rather than ordinary Django foreign keys across databases.

A scalar ID is not proof of existence or tenant ownership. Services must validate referenced records against the owning database and enforce company ownership. Never accept a client-provided `company_id` as authorization context.

## 5. Tenant isolation

Every business list, detail, create, update, delete, and action endpoint must scope access to the authenticated user's company. Tenant isolation should be enforced in querysets and service-layer validation, with two-company regression tests for both read and write paths.

## 6. Cross-domain workflows

### Sales and Inventory

Sales confirmation/cancellation coordinates writes in the Sales and Inventory databases. The workflow uses explicit pending states, local transactions/row locks, and deterministic idempotency keys. This is a retryable saga-style workflow, not a distributed ACID transaction.

### Procurement and Inventory

Purchase orders, goods receipts, and supplier returns are owned by Procurement. Receipt/return operations coordinate inventory changes and must preserve partial-quantity accounting, tenant validation, idempotency, and retry/recovery behavior.

## 7. Operational and interface boundaries

- OpenAPI schema: `/api/schema/`.
- Swagger UI: `/api/docs/`.
- Liveness: `/api/health/live/`.
- Readiness: `/api/health/ready/`.
- Audit event API: `/api/audit/events/`.

Production deployment still requires per-database least-privilege roles, TLS termination and trusted proxy configuration, shared throttling cache, backup/restore drills, monitoring, and operational incident procedures.

## 8. Future evolution toward microservices

Do not split the project merely because it uses multiple databases. A deliberate migration to independently deployable services would require:

1. Stable versioned service contracts and ownership of API schemas.
2. Explicit synchronous APIs and/or asynchronous events for inter-domain communication.
3. Outbox/inbox or equivalent reliable event delivery where required.
4. Retry, dead-letter, idempotency, and reconciliation policies.
5. Independent deployment, configuration, secrets, health checks, and observability.
6. Data migration and backward-compatible rollout plans.

Keep the modular monolith until independent deployment or scaling provides a measurable benefit.

## 9. Verification boundary

Architecture documentation does not prove runtime correctness. Validate each database alias from a clean schema, run migrations and the full PostgreSQL-backed test suite, verify role grants, and test multi-domain failure/retry scenarios before release.
