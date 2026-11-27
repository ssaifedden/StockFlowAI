# Security and API Review

**Scope:** Static review of the current feature branch. This document records findings from the current views, serializers, services, URLs, and permission implementation. It is not a penetration test, and no Django tests or database-backed checks have been run.

## Executive summary

The project already applies company scoping in several querysets and derives `company_id` from the authenticated user on create operations. Catalog endpoints also use the custom role-permission check. However, the same authorization policy is not consistently applied across Inventory, CRM, and Sales. In addition, IDs that cross database boundaries are accepted without verifying that the referenced product or customer belongs to the authenticated company.

These are priority issues to resolve before exposing the API to real customers.

## Findings

### High — Inventory endpoints do not enforce module-level role permissions

**Evidence:** `inventory/views.py` defines warehouse, stock-balance, stock-movement, stock-in, stock-out, stock-adjustment, and bulk stock-out endpoints without `get_permissions()` or an explicit permission class. They therefore rely on the project-wide DRF default, currently authentication-only.

**Risk:** Any authenticated user in a company may be able to perform stock mutations, regardless of their assigned role or intended responsibilities.

**Recommended action:** Define and seed the intended permission codes (for example, view/manage warehouse and stock permissions), then apply `HasRolePermission` consistently to read and write operations. Do not guess permission codes in application code until the canonical permission catalogue and role assignments are confirmed.

### High — CRM endpoints do not enforce role permissions

**Evidence:** `crm/views.py` scopes customer and supplier querysets by `request.user.company_id`, but does not declare role-based permissions.

**Risk:** All authenticated users may be able to create, modify, or deactivate customers and suppliers, even if their role should be read-only or have no CRM access.

**Recommended action:** Add explicit view/manage permission checks for customer and supplier operations, based on the canonical permission catalogue.

### High — Sales endpoints do not enforce role permissions

**Evidence:** `sales/views.py` scopes sales-order querysets by company, but does not declare role-based permissions.

**Risk:** Any authenticated user may be able to create or modify draft sales orders and delete draft orders.

**Recommended action:** Apply explicit sales-order view/create/update permissions and ensure status transitions are separately authorized when confirmation/cancellation workflows are introduced.

### High — Cross-database customer and product IDs are not validated against the tenant

**Evidence:**
- `sales/serializers.py` accepts `customer_id` and each item's `product_id` as scalar IDs. No lookup confirms that these records exist in CRM/Catalog or belong to the authenticated user's company.
- `inventory/serializers.py` accepts `product_id`; `inventory/services.py` uses it to create or update stock records without a Catalog-side company/product validation.

**Risk:** A caller may submit an ID belonging to another company, or a nonexistent ID. Because these are scalar cross-database references, ordinary database foreign keys do not protect the relationship.

**Recommended action:** Add application/service-layer validation against the owning service/database before committing the local transaction. Derive the company from the authenticated principal, never from request data. Define clear behavior for unavailable downstream services and avoid partial writes.

### Medium — Catalog detail views treat every non-GET method as a write permission

**Evidence:** `catalog/views.py` selects `VIEW_PRODUCTS` only for GET and `MANAGE_PRODUCTS` for every other method.

**Risk:** The policy is implicit for HEAD/OPTIONS and future HTTP methods. It is harder to audit than an explicit safe-method/write-method mapping.

**Recommended action:** Use DRF's `SAFE_METHODS` for read access and explicitly reject unsupported methods through the normal DRF method handling. Add tests for GET, HEAD, OPTIONS, POST, PUT/PATCH, and DELETE as appropriate.

### Medium — CRM soft-delete behavior is not consistently documented as an API contract

**Evidence:** Customer and supplier detail querysets exclude inactive records, and DELETE changes `is_active` to false.

**Risk:** Clients cannot retrieve an inactive record through the normal detail endpoint, and repeated DELETE behavior may return 404 rather than an idempotent success. This may be intended, but it should be explicit.

**Recommended action:** Document soft-delete semantics and test repeated deletion, filtering, and restoration policy (if restoration is supported).

### Medium — Custom user model's superuser semantics need review

**Evidence:** `accounts.User` extends `AbstractBaseUser`, not `PermissionsMixin`. `UserManager.create_superuser()` sets `is_staff` and `is_active`, but the model has no `is_superuser` field or Django's standard permission methods from `PermissionsMixin`.

**Risk:** Django admin and built-in permission expectations may not behave as intended for a created superuser.

**Recommended action:** Decide whether Django admin superuser support is required. If yes, integrate `PermissionsMixin` and the corresponding schema safely, or implement and document a deliberate custom admin authorization model. Validate against the existing unmanaged auth schema before changing migrations.

## Positive controls already present

- Catalog category/product querysets are scoped by the authenticated user's company.
- Catalog create operations assign `company_id` from the authenticated user.
- Product serializer checks that a selected category belongs to the user's company.
- CRM querysets are company-scoped and create operations derive `company_id` from the authenticated user.
- Inventory stock operations verify that the warehouse is active and belongs to the supplied company ID; API views derive that company ID from the authenticated user.
- Sales order querysets are company-scoped, and create operations derive company and creator IDs from the authenticated user.
- Bulk stock-out uses an idempotency key and executes its local stock changes in an inventory-database transaction.

## Recommended implementation order

1. Confirm the canonical permission codes and intended role matrix for Catalog, Inventory, CRM, and Sales.
2. Enforce role permissions on every business endpoint.
3. Add tenant-aware validation for cross-database customer/product references.
4. Add API tests for unauthenticated access, role denial, company isolation, invalid foreign IDs, and successful authorized operations.
5. Run checks and tests against the actual PostgreSQL databases and existing schema before merging.

## Validation status

- Static source review: completed for the files listed in this document.
- Automated tests: not run.
- Database/schema validation: not run.
- Security penetration testing: not performed.
