# StockFlowAI — Architecture Notes

## 1. Current architecture

StockFlowAI is currently organized as a **Django modular monolith with service-oriented app boundaries and separate database aliases**. The repository routes each business app to a dedicated database through `StockFlowRouter`.

This is a useful foundation for a future microservices architecture, but it is not yet a set of independently deployable microservices: the apps currently share one Django project, one application runtime, one URL configuration, and one deployment unit.

## 2. Application boundaries

| Django app | Responsibility | Database alias | Current URL prefix |
|---|---|---|---|
| `accounts` | Users, authentication, roles and permissions | `default` (authentication DB) | `/api/auth/` |
| `catalog` | Product and category records | `catalog` | `/api/catalog/` |
| `inventory` | Warehouses, stock balances, stock operations and movements | `inventory` | `/api/inventory/` |
| `crm` | Customers and suppliers | `crm` | `/api/crm/` |
| `sales` | Sales orders and order items | `sales` | `/api/sales/` |

The route prefixes are registered in `config/urls.py`. Database routing is implemented in `config/db_routers.py`.

## 3. Database ownership and cross-service references

Each business app owns its own database alias. Several models intentionally store identifiers such as `company_id`, `product_id`, `customer_id`, and `created_by` as scalar fields rather than Django foreign keys to models owned by another app/database.

This avoids cross-database foreign-key assumptions. It also means that the application layer must validate referenced records through an explicit service/API boundary or a carefully controlled lookup. A numeric identifier alone does not prove that the referenced record exists or belongs to the same company.

## 4. Tenant isolation

Business models include `company_id` fields, and some uniqueness constraints are scoped by company (for example, category name, product SKU, and sales order number).

Every list, detail, create, update, delete, and business operation must derive the tenant from the authenticated user or a trusted server-side context. Never trust a client-supplied `company_id` as authorization. Detail lookups must filter by both the object identifier and the authenticated user's company.

Tenant-isolation tests are required for every business app before production use.

## 5. Important business invariants visible in the models

- Product SKU uniqueness is scoped to a company.
- A company can have at most one active default warehouse, enforced by a conditional unique constraint.
- Stock balance quantity and minimum stock cannot be negative.
- Stock movement quantity must be positive; before/after quantities cannot be negative.
- Stock operation idempotency keys are unique per company.
- Sales order number is unique per company.
- Sales order and sales item monetary/quantity fields have non-negative or positive database constraints.

These database constraints are a second line of defense. API/service validation and transaction handling are still required.

## 6. Suggested request flow

1. Client sends a request to the relevant `/api/<service>/` endpoint with its authentication token.
2. Authentication resolves the user.
3. Permission checks authorize the requested action.
4. The service derives the user's company on the server side.
5. The service validates all referenced IDs and company ownership.
6. The service performs its own database writes using its routed database alias and appropriate transaction/locking strategy.
7. The API returns a stable response and does not expose internal database details.

## 7. Current gaps to close before calling this production-ready

- Verify that every business endpoint enforces role/permission checks, not only authentication.
- Verify tenant scoping on every queryset and object lookup.
- Define how services validate cross-database references (catalog product IDs, CRM customer IDs, account/user IDs).
- Review transaction boundaries for workflows that touch more than one database. Django transactions do not provide a single atomic transaction across independent database aliases.
- Add reliable idempotency and concurrency tests for stock operations.
- Define invoice and payment ownership/boundaries; these are not represented in the currently inspected URL/model files.
- Add API schema/documentation and integration tests.
- Decide whether and when to split apps into separately deployable services. That future step needs service-to-service APIs/events, independent deployment/configuration, observability, and failure-handling; separate database aliases alone do not make an application a microservice.

## 8. Validation status

This document describes the repository structure inspected on branch `feat/auth-security-hardening`. It is architecture documentation, not proof that endpoints or database behavior have passed runtime tests. Run Django checks, app tests, and multi-database integration tests in the project environment before merging or deployment.
