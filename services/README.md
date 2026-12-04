# StockFlowAI services

This directory contains independently runnable domain services. Each extracted service owns its project/settings, dependencies, migrations, runtime container and database configuration.

## Extracted service

- `auth-service/` — first extraction slice implemented on `feat/microservices-migration-foundation`. Owns company identity, users, roles, permissions, token lifecycle and RBAC. It has a dedicated PostgreSQL database and protected token introspection endpoint.

## Planned extractions

- `catalog-service/`
- `crm-service/`
- `inventory-service/`
- `sales-service/`
- `purchases-service/`
- `reporting-service/`
- `ai-service/` (only if its lifecycle warrants a separate service)

A domain is added here only when its real models, APIs, authorization and data ownership can be moved behind a coherent boundary. The root Django project remains the legacy monolith for domains not yet extracted.

See [the architecture and migration contract](../docs/architecture/MICROSERVICES_ARCHITECTURE.md) and [the Auth Service guide](./auth-service/README.md).
