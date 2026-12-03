# StockFlowAI API Reference

> Canonical route inventory: [Implemented API Catalogue](IMPLEMENTED_API_CATALOGUE.md).

The application exposes a generated OpenAPI schema and Swagger UI:

- `GET /api/schema/` — machine-readable OpenAPI schema.
- `GET /api/docs/` — interactive Swagger UI.

Protected endpoints use Django REST Framework token authentication:

```http
Authorization: Token <token>
```

The API is organized by business domain:

| Domain | Base path | Owning database |
|---|---|---|
| Accounts | `/api/auth/` | `default` / authentication |
| Catalogue | `/api/catalog/` | `catalog` |
| Inventory | `/api/inventory/` | `inventory` |
| CRM | `/api/crm/` | `crm` |
| Sales and invoicing | `/api/sales/` | `sales` |
| Procurement | `/api/purchases/` | `purchases` |
| Reports and exports | `/api/reports/` | Read-only aggregation across domain databases |
| Audit | `/api/audit/` | `default` / authentication |
| Health | `/api/health/` | Operational dependency checks |

## Permissions

Run `python manage.py sync_permission_codes` against the authentication database to synchronize permission definitions. This command does not grant permissions to roles. Assign the appropriate permission codes to roles before using protected business endpoints.

## Tenant and transaction boundaries

Company ownership is derived from the authenticated user; clients must not be trusted to choose their own tenant. Cross-database references are validated in application code. The separate PostgreSQL databases do not share one atomic transaction, so workflows spanning domains rely on explicit state transitions, idempotency, retries, and reconciliation.

## Contract and verification

The route catalogue describes registered endpoints and their high-level purpose. Use the generated OpenAPI schema for serializer-level request/response details. A registered route is not proof of production readiness: tenant isolation, role permissions, error handling, and failure recovery must be verified against PostgreSQL using the automated test suite.
