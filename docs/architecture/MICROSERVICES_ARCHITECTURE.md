# StockFlowAI — Microservices Architecture

**Status:** Migration complete on the main line (2026-12-05). The root Django monolith has been retired; its code is preserved at git tag `legacy-monolith-final` for data import and reference.

## Current state
The original backend was a Django modular monolith with multiple PostgreSQL aliases, not true microservices. Extracted services now run as independent Django projects with separate databases and service-owned migrations.

## Extracted on this branch
- **Auth Service:** independent project/database, login/logout, user administration, RBAC and protected token introspection.
- **Catalog Service:** independent project/database, category/product CRUD, tenant scoping, SKU uniqueness, price validation, soft deactivation and Auth Service permission validation.
- **CRM Service:** independent project/database, tenant-scoped customer/supplier CRUD and protected customer snapshot contract.
- **Inventory Service:** independent project/database, warehouses, balances, movements, idempotent stock operations, transfers/counts and protected internal stock orchestration.
- **Sales Service:** independent project/database, orders, invoices, invoice numbering, idempotent payments and PDF generation; Catalog/CRM reads and Inventory stock mutations use private HTTP contracts.
- **Purchases Service:** independent project/database, purchase orders, goods receipts, supplier returns and approvals; Catalog/CRM snapshots and Inventory stock changes use private HTTP contracts.
- **Reporting Service:** independent project/database and API; consumes Sales, Purchases and Inventory events into local event-fact projections without querying domain databases. Its inventory and purchase summaries are currently partial and eventually consistent.
- **Audit Service:** independent project/database; consumes `audit.<service>.api_mutation` events published through each service's transactional outbox and stores an append-only, company-scoped audit trail at `/api/audit/events/`. Includes an idempotent `import_legacy_audit` command.
- **API Gateway:** routes `/api/auth/*`, `/api/catalog/*`, `/api/crm/*`, `/api/inventory/*`, `/api/sales/*`, `/api/purchases/*`, `/api/reports/*`, `/api/documents/*` and `/api/audit/*` to their owning services; remaining API routes still go to the legacy monolith.
- **Controlled imports:** explicit, ID-preserving import commands exist for Auth, Catalog, CRM, Inventory, Sales and Purchases; imports are opt-in and do not run automatically.

## Former monolith responsibilities
Everything the monolith served now has an owner: audit trail → Audit Service; readiness → `GET /api/<prefix>/health/` on each service; OpenAPI → `GET /api/<prefix>/schema/` on each service, aggregated by the gateway at `/api/docs/`. Django admin was not carried over. The gateway has no fallback and returns 404 for unknown `/api/` paths. AI remains planned and has no runnable service.

Sales, Purchases and Inventory persist transactional Outbox events in their own databases and publish through dedicated RabbitMQ workers. Reporting consumes Sales, Purchases and Inventory events with a durable queue and idempotent Inbox, then stores event-fact projections in its own database. A separate Reporting archive worker drains the durable all-events RabbitMQ archive queue into append-only JSONL files on a named persistent volume; it fsyncs each record before acknowledging the delivery and retains malformed envelopes in a separate repair file. This creates a durable local archive from the time the queue binding is active, but does not recreate earlier history or replace off-host immutable backups. Sales invoice/order/payment/void, Inventory movement, and Purchases order/receipt/return events are represented in the current projections. Reporting remains eventually consistent and incomplete: inventory summaries are movement-based rather than live balance/valuation reports, and purchase financial projections are partial. Historical completeness requires a trusted event archive; legacy current-state tables must not be used to fabricate event history.

Sales confirmation/cancellation and Purchases goods-receipt/supplier-return workflows now persist SagaExecution/SagaStep records in their respective service databases, use leases and bounded retry backoff, and reuse stable Inventory idempotency keys. Sales cancellation compensates the original stock deduction through an idempotent stock-in operation. Exhausted Sales sagas remain terminal for operator review; Purchases retries are gated by their scheduled retry time. Automated regression tests cover key success, failure, retry, and idempotency paths. Remaining release gates include broader cross-service failure testing, off-host Reporting archive backup, historical backfill and reconciliation, real-data import/reconciliation, frontend browser E2E, monitoring/backup/rollback validation, and an approved gateway cutover. Do not cut over any domain until its import, reconciliation, permission parity, failure recovery and end-to-end verification are complete.

## Target ownership
| Service | Owns | Must not own |
|---|---|---|
| Auth | Companies, users, credentials, roles, permissions, token lifecycle | Product, stock, CRM or order records |
| Catalog | Categories, products, SKU/barcode rules | Stock balances or sales order lines |
| CRM | Customers and suppliers | Orders, invoices or purchase receipts |
| Inventory | Warehouses, balances, movements, transfers, counts, reservations | Product master data |
| Sales | Orders, invoices, invoice lines, payments and numbering | Inventory balances or customer master data |
| Purchases | Purchase orders, receipts, supplier returns | Inventory balances or supplier master data |
| Reporting | Reporting projections and export orchestration | Authoritative transactional records |
| Audit | Append-only audit trail of API mutations | Business state or authorization decisions |
| Gateway | Routing, request IDs, edge rate limits and forwarding | Business rules or persistent business entities |

## Communication and reliability rules
1. REST is for immediate request/response commands and validation; RabbitMQ events drive durable projections and asynchronous workflows.
2. The current event envelope contains `event_id`, `event_type`, `aggregate_type`, `aggregate_id`, `occurred_at`, and `payload`. A future envelope-version/correlation contract must be introduced compatibly before consumers depend on additional fields.
3. Producers persist domain changes and an Outbox row in the same local transaction. Publishers retry; consumers persist Inbox/idempotency keys.
4. No distributed DB transactions and no cross-service ORM foreign keys. Use Saga orchestration and compensating actions.
5. Every service validates tenant scope and permissions. Never trust client-supplied tenant IDs or gateway-only authorization. Public gateway routing must block private service-to-service endpoints.

## Migration order
1. Auth and gateway foundation.
2. Catalog ownership and downstream API/event integration.
3. CRM ownership and downstream API/event integration.
4. Inventory ownership with preserved stock locking/idempotency and protected Catalog validation.
5. Sales and Purchases ownership with durable Saga/outbox/inbox workflows and cross-domain integration — code extraction is implemented; broader failure/recovery verification remains a release gate.
6. Audit AI data readiness and security boundaries before deciding whether a separate AI service is justified; no AI service is currently implemented.
7. Complete Reporting projections, off-host archive backup, trusted historical backfill/reconciliation, and operator replay procedures.
8. ✅ Gateway cutover and monolith retirement (2026-12-05). Real-data import/reconciliation with the `import_legacy_*` and `audit_legacy_*` commands remains an operational step.

A domain is complete only when its own runtime, database, migrations, API, authorization, inter-service contracts, gateway route, import/reconciliation, automated tests, operational monitoring and rollback path are all verified. Extracted service code is not the same as completed production migration.
