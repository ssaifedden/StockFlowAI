# StockFlowAI services

This directory is the destination for independently runnable Django services. Each extracted service will have its own project/settings, dependency manifest, migrations, Dockerfile, health endpoint and service-owned database configuration.

Planned service directories:

- `auth-service/`
- `catalog-service/`
- `inventory-service/`
- `crm-service/`
- `sales-service/`
- `purchases-service/`
- `reporting-service/`
- `ai-service/` (only if separated from reporting/business intelligence)

**Important:** these directories are intentionally not populated with placeholder Django projects. A service is added when its real models, APIs, permissions and workflows can be moved behind a coherent boundary. Until then, the existing root Django project is the legacy monolith and remains the migration source.

See [the architecture and migration contract](../docs/architecture/MICROSERVICES_ARCHITECTURE.md).
