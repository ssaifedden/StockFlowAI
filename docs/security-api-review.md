# Security and API Review

**Scope:** Static review of the current feature branch after the authentication and tenant-security implementation. This is not a penetration test. Automated tests and database-backed checks have not yet been executed in the project's real PostgreSQL multi-database environment.

## Executive summary

The feature branch now applies role-based permissions to Catalog, Inventory, CRM, and Sales APIs; derives tenant ownership from the authenticated user; validates scalar cross-database references; and enforces sales-order lifecycle rules. A permission-catalog synchronization command is included.

The remaining work is operational verification: synchronize permission definitions, assign them to the intended roles, run the full test suite against the configured databases, and validate the existing schema. The custom user model's Django admin/superuser integration and production throttling cache also need a deliberate decision before production use.

## Implemented controls

### Authentication and account security

- Login validates credentials through Django authentication and applies a scoped login throttle.
- Login rotates the user's token; logout revokes the current token.
- User creation validates passwords and normalizes email addresses.
- Only users who already hold the ADMIN role can assign ADMIN or MANAGER roles.
- API defaults require authentication and apply anonymous/authenticated throttling.

### Role-based authorization

- Catalog reads require VIEW_PRODUCTS; writes require MANAGE_PRODUCTS.
- Inventory reads require VIEW_STOCK; stock mutations require MANAGE_STOCK; warehouse creation requires MANAGE_WAREHOUSES.
- CRM customer and supplier reads/writes use separate view/manage permission codes.
- Sales order reads require VIEW_SALES; creation, modification, deletion, confirmation, and cancellation require MANAGE_SALES.
- RolePermissionRequiredMixin resolves the required permission from the HTTP method and fails closed when no code is configured.

Run `python manage.py sync_permission_codes` against the auth database to create/update permission definitions. This command deliberately does not grant permissions to roles. Appropriate rows must be assigned in `role_permissions` before the protected APIs can be used.

### Tenant isolation and cross-database references

- Catalog, CRM, Inventory, and Sales querysets are scoped by the authenticated user's company.
- Create operations derive company ownership from the authenticated user, not request payloads.
- Inventory validates product ownership and active status against the Catalog database before new stock mutations.
- Inventory balance and movement listings verify both the row's company and its warehouse's company.
- Sales validates customer and product ownership and active status against CRM/Catalog before creating or updating order items.
- CRM customer/supplier detail endpoints use tenant-scoped querysets and soft deletion.
- Sales status transitions lock the order row in the Sales database and validate allowed state transitions.

Cross-database validation is performed through application-level queries. It is not a distributed transaction, so downstream changes can still race with local writes; integration tests and an explicit consistency strategy remain necessary.

### Sales order integrity

- Line totals and order totals are rounded to currency precision using ROUND_HALF_UP.
- PATCH supports nested item replacement and discount-only recalculation.
- Only DRAFT orders can be modified or deleted.
- Confirm/cancel endpoints validate lifecycle transitions while holding a row lock.

### Inventory idempotency

Bulk stock-out uses an idempotency key and executes local inventory changes in a transaction. Matching retries return the original operation; a retry no longer fails solely because a referenced catalog product was deactivated after the original successful operation.

## Remaining risks and operational work

### Medium — Custom user/admin permission integration

**Evidence:** `accounts.User` extends `AbstractBaseUser`, not `PermissionsMixin`. The model does not expose Django's standard `is_superuser` field and permission methods.

**Risk:** Django admin and built-in permission expectations may not behave as intended if user administration is enabled.

**Action:** Decide whether Django admin superuser support is required. If yes, integrate `PermissionsMixin` and the corresponding schema safely, or implement a deliberate custom admin authorization model. Validate against the existing unmanaged auth schema before changing migrations.

### Medium — Shared throttling cache

The current throttle configuration may use local cache behavior. In a multi-worker deployment, configure a shared cache such as Redis so rate limits are consistent across application workers.

### Medium — Cross-database consistency

Catalog/CRM checks and Sales/Inventory writes occur in separate databases. They cannot be committed atomically with the current architecture. Define retry, reconciliation, and failure behavior before high-volume production use.

## Validation status

- Static review of relevant source files: performed.
- Code changes committed to `feat/auth-security-hardening`.
- Automated tests: **not run**.
- `python manage.py check`: **not run**.
- PostgreSQL multi-database/schema validation: **not run**.
- Permission definitions and role grants in the live auth database: **not verified**.
- Penetration testing: **not performed**.

Before merge, run `python manage.py check`, synchronize permission definitions, assign role grants, run the complete test suite with all configured databases available, and resolve any failures. Do not treat this branch as production-ready until those checks pass.
