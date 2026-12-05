# StockFlowAI services

This directory contains independently runnable domain services. Each extracted service owns its project/settings, dependencies, migrations, runtime container and database configuration.

## Extracted services
- `auth-service/` — owns companies, users, roles, permissions, token lifecycle and RBAC.
- `catalog-service/` — owns categories and product master data, with its own PostgreSQL database and CRUD API. It authenticates principals through Auth Service introspection and enforces permission claims.
- `crm-service/` — owns customers and suppliers, with its own PostgreSQL database, tenant-scoped APIs, and Auth Service permission validation.
- `inventory-service/` — owns warehouses, balances, movements, idempotent stock operations, transfers and stock counts. It validates scalar product references through protected Catalog contracts.
- `sales-service/` — owns sales orders, invoice snapshots, invoice numbering and idempotent invoice payments. It uses private Catalog/CRM lookups and Inventory stock orchestration APIs.
- `purchases-service/` — owns purchase orders, goods receipts and supplier returns; it uses private Catalog/CRM snapshots and idempotent Inventory stock APIs.
- `reporting-service/` — owns event-fed read models and reporting APIs; it consumes Sales, Purchases and Inventory events through RabbitMQ and never reads domain databases directly. Its current inventory/purchase projections are intentionally partial and eventually consistent.
- `audit-service/` — owns the append-only, company-scoped audit trail. Every service records authenticated API mutations through `eventing.audit.AuditOutboxMiddleware` into its local outbox; the Audit Service consumes `audit.#` events from RabbitMQ. Replaces the monolith `auditlog` app.
- `document-service/` — owns company-scoped document metadata, private original-file storage, upload/download/archive APIs, extraction-attempt records, and human field review. Its current extraction provider is a foundation/mock implementation, not production OCR; it never creates stock or financial records.

## Planned extractions
- `ai-service/` (only if its lifecycle warrants a separate service)

The root Django monolith was retired on 2026-12-05; its code is kept at git tag `legacy-monolith-final`. All shared runtime code lives in `services/eventing/` (outbox, inbox, sagas, audit middleware) and `services/common/` (readiness probe, OpenAPI).

See [the architecture and migration contract](../docs/architecture/MICROSERVICES_ARCHITECTURE.md), [Auth Service](./auth-service/README.md), and [Catalog Service](./catalog-service/README.md), [Inventory Service](./inventory-service/README.md), [Sales Service](./sales-service/README.md), and [Purchases Service](./purchases-service/README.md), and [Reporting Service](./reporting-service/README.md), and [Audit Service](./audit-service/README.md).
