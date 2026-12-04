# StockFlowAI — Microservices Architecture

**Status:** Incremental strangler migration. The root Django application remains the legacy runtime for domains not yet extracted.

## Current state
The original backend was a Django modular monolith with multiple PostgreSQL aliases, not true microservices. Extracted services now run as independent Django projects with separate databases and service-owned migrations.

## Extracted on this branch
- **Auth Service:** independent project/database, login/logout, user administration, RBAC and protected token introspection.
- **Catalog Service:** independent project/database, category/product CRUD, tenant scoping, SKU uniqueness, price validation, soft deactivation and Auth Service permission validation.
- **API Gateway:** routes `/api/auth/*` to Auth Service and `/api/catalog/*` to Catalog Service; remaining API routes still go to the legacy monolith.
- **Controlled imports:** explicit legacy auth and catalog import commands; no automatic destructive migration.

## Still in the monolith
CRM, Inventory, Sales, Purchases, Reporting and AI remain to be extracted. Downstream Inventory/Sales/Purchases still have legacy direct model/database dependencies on Catalog and must be converted to Catalog API contracts or local event-fed projections before full catalog cutover. Therefore, the Catalog service is implemented but production traffic must not be switched until data import, downstream compatibility and verification are complete.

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
4. Inventory ownership with preserved stock locking/idempotency and Catalog validation contract.
5. Sales and Purchases with durable Saga/outbox/inbox workflows.
6. Reporting/AI using projections and events.
7. Gateway cutover, reconciliation, then retire legacy modules only after verified migration.

A domain is complete only when its own runtime, database, migrations, API, authorization, inter-service contracts, gateway route, import/reconciliation and rollback path are all implemented. Automated tests are deliberately deferred until the implementation phase is complete, as requested.
