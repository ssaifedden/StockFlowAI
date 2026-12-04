# StockFlowAI — Microservices Architecture

**Status:** Incremental strangler migration. The root Django application remains the legacy runtime for domains not yet extracted.

## Current state
The original backend was a Django modular monolith with multiple PostgreSQL aliases, not true microservices. Extracted services now run as independent Django projects with separate databases and service-owned migrations.

## Extracted on this branch
- **Auth Service:** independent project/database, login/logout, user administration, RBAC and protected token introspection.
- **Catalog Service:** independent project/database, category/product CRUD, tenant scoping, SKU uniqueness, price validation, soft deactivation and Auth Service permission validation.
- **CRM Service:** independent project/database, tenant-scoped customer/supplier CRUD and protected customer snapshot contract.
- **Inventory Service:** independent project/database, warehouses, balances, movements, idempotent stock operations, transfers/counts and protected internal stock orchestration.
- **Sales Service:** independent project/database, orders, invoices, invoice numbering, idempotent payments and PDF generation; Catalog/CRM reads and Inventory stock mutations use private HTTP contracts.
- **Purchases Service:** independent project/database, purchase orders, goods receipts, supplier returns and approvals; Catalog/CRM snapshots and Inventory stock changes use private HTTP contracts.
- **API Gateway:** routes `/api/auth/*`, `/api/catalog/*`, `/api/crm/*`, `/api/inventory/*`, `/api/sales/*` and `/api/purchases/*` to their owning services; remaining API routes still go to the legacy monolith.
- **Controlled imports:** explicit, ID-preserving import commands exist for Auth, Catalog, CRM, Inventory, Sales and Purchases; imports are opt-in and do not run automatically.

## Still in the monolith
Reporting and AI remain to be extracted. Sales, Purchases and Inventory now share transactional Outbox/Inbox persistence and RabbitMQ topic publishing workers. Sales and Purchases emit key lifecycle/stock events inside their local transactions. Consumer bindings, event-fed reporting projections, retry/dead-letter policies and full Saga orchestration/compensation remain outstanding. Do not cut over any domain until imports, reconciliation, failure recovery and end-to-end verification are complete.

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
| Gateway | Routing, request IDs, edge rate limits and forwarding | Business rules or persistent business entities |

## Communication and reliability rules
1. REST is for immediate request/response commands and validation; RabbitMQ events drive durable projections and asynchronous workflows.
2. Every event uses a versioned envelope: `event_id`, `event_type`, `event_version`, `occurred_at`, `correlation_id`, `tenant_id`, and `data`.
3. Producers persist domain changes and an Outbox row in the same local transaction. Publishers retry; consumers persist Inbox/idempotency keys.
4. No distributed DB transactions and no cross-service ORM foreign keys. Use Saga orchestration and compensating actions.
5. Every service validates tenant scope and permissions. Never trust client-supplied tenant IDs or gateway-only authorization.

## Migration order
1. Auth and gateway foundation.
2. Catalog ownership and downstream API/event integration.
3. CRM ownership and downstream API/event integration.
4. Inventory ownership with preserved stock locking/idempotency and protected Catalog validation.
5. Sales ownership with durable Saga/outbox/inbox workflows, followed by durable distributed workflows and cross-domain integration.
6. Reporting/AI using projections and events.
7. Gateway cutover, reconciliation, then retire legacy modules only after verified migration.

A domain is complete only when its own runtime, database, migrations, API, authorization, inter-service contracts, gateway route, import/reconciliation and rollback path are all implemented. Automated tests are deliberately deferred until the implementation phase is complete, as requested.
