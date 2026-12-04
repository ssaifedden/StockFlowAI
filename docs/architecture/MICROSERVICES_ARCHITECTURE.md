# StockFlowAI — Microservices Architecture

**Status:** Architecture baseline for an incremental migration. The existing Django application remains the production runtime until each domain is extracted and the frontend is routed through the gateway.

## Current state (do not misrepresent)

The current backend is a **Django modular monolith with six PostgreSQL database aliases**. Each domain has a separate database, but all domains still run in one Django process, share one settings module, and import each other's Python models. This is not yet a microservices deployment.

The current codebase is preserved as the migration source of truth. No existing business workflow or database is deleted by this migration foundation.

## Migration progress on this branch

- **Auth Service:** extracted into an independent Django project with its own PostgreSQL schema, migrations, login/logout and user/RBAC APIs, protected token introspection, explicit legacy-data import, and Docker runtime.
- **API Gateway:** Nginx routes Auth endpoints to the new service and temporarily forwards all other API routes to the legacy monolith.
- **Compatibility bridge:** the legacy monolith can introspect Auth Service tokens and maintain a minimal local user/role projection so existing business ORM relations continue to work during extraction.
- **Not yet extracted:** Catalog, CRM, Inventory, Sales, Purchases, Reporting and AI. No full-project microservices cutover is claimed.

The Auth Service data import and environment configuration are operator-controlled. Do not send real frontend traffic through the new gateway until the legacy auth data has been imported and the monolith's `AUTH_SERVICE_URL` and shared secret are configured.

## Target runtime

```text
React frontend
     |
     v
API Gateway (single public API origin)
     |
     +---- Auth Service -------- auth_db
     +---- Catalog Service ----- catalog_db
     +---- Inventory Service -- inventory_db
     +---- CRM Service -------- crm_db
     +---- Sales Service ------ sales_db
     +---- Purchases Service -- purchases_db
     +---- Reporting Service - reporting_db / read models
     +---- AI Service --------- ai_db (only if its lifecycle warrants a separate service)
                    |
                    +---- RabbitMQ event broker
```

Each service must be an independently runnable process, own its schema and migrations, and be the only service allowed to write its database. Services may keep their own local read models/projections, but must not query another service's database.

## Service ownership

| Service | Owns | Must not own |
|---|---|---|
| Auth | Companies, users, credentials, roles, permissions, token/session lifecycle | Product, stock, CRM or order records |
| Catalog | Categories, products, SKU/barcode rules | Stock balances or sales order lines |
| Inventory | Warehouses, balances, movements, transfers, counts, stock reservations | Product master data |
| CRM | Customers and suppliers | Orders, invoices or purchase receipts |
| Sales | Sales orders, invoices, invoice lines, payments and numbering | Inventory balances or customer master data |
| Purchases | Purchase orders, receipts, supplier returns | Inventory balances or supplier master data |
| Reporting | Reporting projections and export orchestration | Authoritative transactional records |
| Gateway | Routing, request IDs, edge-level rate limits and forwarding | Business rules or persistent business entities |

## Communication rules

1. Synchronous REST is for request/response validation and commands that need an immediate result.
2. RabbitMQ events are for durable cross-service notifications and eventual-consistency projections.
3. Events use a versioned envelope: `event_id`, `event_type`, `event_version`, `occurred_at`, `correlation_id`, `tenant_id`, and `data`.
4. Producers persist domain changes and an Outbox record in the same local database transaction. A publisher delivers Outbox records with retries; consumers use an Inbox/idempotency key.
5. No distributed database transaction and no cross-service ORM foreign key. Use Saga orchestration/compensation for multi-service workflows.
6. Every request and event is tenant-scoped. The gateway is not trusted as the only authorization boundary; each service validates the authenticated principal and required permission.
7. Internal service endpoints require service-to-service authentication. Never trust client-supplied tenant IDs.

## Migration strategy

This is a strangler migration. The current monolith remains available while routes are moved service by service. A domain is considered extracted only when all of the following are true:

- It has its own Django project/process and independent configuration.
- It connects only to its own database.
- Its models, migrations, API and domain logic live inside its service boundary.
- Cross-domain Python imports and database access have been replaced with HTTP contracts/events.
- The API Gateway routes that domain to the new service.
- The frontend continues to use a stable gateway API contract.
- Rollback/compatibility behavior is documented.

## Extraction order

1. **Foundation and contract definitions** — service layout, environment contract, gateway boundary, event envelope and operational conventions.
2. **Auth** — establish service-issued verifiable access tokens and permission claims/introspection; migrate users and role management without breaking tenant isolation.
3. **Catalog** — move product/category ownership; Inventory/Sales/Purchases consume Catalog API/events, not Catalog ORM models.
4. **CRM** — move customer/supplier ownership and replace direct ORM validation.
5. **Inventory** — move stock operations behind an internal API; preserve idempotency and locking semantics.
6. **Sales and Purchases** — extract each workflow and implement durable Saga/outbox/inbox handling around stock operations.
7. **Reporting and AI** — consume events/read models instead of querying transactional databases.
8. **Cutover and retirement** — gateway route cutover, data reconciliation, remove monolith routes/apps only after verified migration.

## Known migration blockers discovered in the source

- Catalog views import `accounts.permissions.HasRolePermission`; authentication and authorization must become service contracts.
- Inventory imports `catalog.models.Product` and queries the Catalog database directly.
- Sales and Purchases call Inventory Python service functions across database aliases.
- Sales/Purchases validate CRM records using direct model imports/queries.
- The existing auth system issues opaque DRF tokens, so a gateway/service token verification strategy must be designed before extracting domain APIs.
- Reports currently need data from multiple domains; they must transition to event-fed projections or explicit API aggregation.

These dependencies are migration work, not permission to retain shared databases in the target architecture.

## Non-goals for this foundation commit

- No claim that any domain has already been extracted.
- No production credentials, secrets, or environment-specific URLs are committed.
- No schema deletion, destructive data migration, or database rename.
- Automated tests are intentionally deferred during the agreed implementation-first phase. Every extracted service must receive a dedicated verification pass before cutover.
