# StockFlowAI Auth Service

Independent Django REST service responsible for tenant identity, users, roles, permissions and token lifecycle.

## Runtime

- Django + Django REST Framework
- One PostgreSQL database configured through `AUTH_DB_*`
- DRF token format is retained temporarily for compatibility with the current React client (`Authorization: Token <key>`).
- Internal services validate a token through `POST /api/auth/internal/introspect/` using `X-Service-Token`. The shared secret is server-to-server only and must never be exposed to the browser.

## Local setup

```bash
python -m venv .venv
# activate the environment
pip install -r services/auth-service/requirements.txt
cp services/auth-service/.env.example services/auth-service/.env
python services/auth-service/manage.py migrate
python services/auth-service/manage.py runserver 0.0.0.0:8001
```

Set the environment variables from `.env.example` in the process environment before starting the service. Provision the auth PostgreSQL database and credentials separately.

## API

- `GET /health/`
- `POST /api/auth/login/` — same token + user response shape as the legacy endpoint.
- `POST /api/auth/logout/`
- `GET /api/auth/me/`
- `GET /api/auth/users/` — requires `MANAGE_USERS`.
- `POST /api/auth/users/create/` — requires `MANAGE_USERS`.
- `PATCH /api/auth/users/<id>/` — company-scoped profile/status/role update; protects self-deactivation and privileged-role assignment.
- `POST /api/auth/internal/introspect/` — internal-only token verification and claims lookup.

## Data ownership and migration warning

This service owns its schema. Do not point it at a shared database while the legacy monolith is writing to the same tables. The current legacy auth database must be backed up and migrated using an explicit, reviewed data migration before traffic is switched. The initial schema is created by this service's Django migrations; no existing data is dropped or rewritten by this code.

## Security and tenant boundaries

- User listing and user updates are filtered by the authenticated user's `company_id`.
- New users inherit the authenticated user's company; the request body cannot select another tenant.
- Only an ADMIN may assign ADMIN/MANAGER roles or change the role/status of a privileged account. A user cannot deactivate themselves or change their own role.
- Deactivating an account revokes its DRF tokens. Logout revokes the current token.
- Internal token introspection requires the server-side `X-Service-Token` shared secret. Never send this secret to the frontend.
- Roles and permission codes are shared reference records in the Auth database; tenant membership is represented by each user's company foreign key.

## Automated tests

From the repository root, run the Auth service test suite inside the Compose service:

```powershell
docker compose --env-file .env -f infra/docker-compose.microservices.yml exec -T auth-service python manage.py test accounts
```

The suite includes health checks, demo-user provisioning/idempotency, company-scoped user listing and updates, tenant ownership on user creation, privileged-role restrictions, self-lockout protection, login and logout token revocation. Run the complete repository CI as well; an Auth-only test pass does not replace cross-service or browser E2E tests.

## Current extraction scope

Login, logout, current-user lookup, user listing/creation/update, role-based permission checks and internal token introspection are implemented in this extraction increment. Company onboarding and full role/permission administration UX, controlled legacy data cutover, cross-service authorization coverage and production identity hardening still require completion and end-to-end verification.

## Import reconciliation

After import, run the read-only row-level comparison:

```bash
docker compose --env-file .env -f infra/docker-compose.microservices.yml exec auth-service python manage.py audit_legacy_auth_data
```

This checks company, user, role, permission and RBAC join rows. Password hashes are compared as stored; token records are intentionally not imported.


## Local test accounts

After the Auth service is healthy and its migrations have run, create three isolated
local demo users (ADMIN, MANAGER and EMPLOYEE). From the repository root in PowerShell:

```powershell
docker compose --env-file .env -f infra/docker-compose.microservices.yml exec -T auth-service python manage.py seed_test_users > test-users-credentials.txt
```

The command generates strong random passwords and prints them once. The output file
is excluded by the root `.gitignore`; keep it local and do not commit or share it.
Existing demo-account passwords are not changed on repeat runs. To rotate only these
dedicated demo accounts and write the new credentials file:

```powershell
docker compose --env-file .env -f infra/docker-compose.microservices.yml exec -T auth-service python manage.py seed_test_users --reset-passwords > test-users-credentials.txt
```

Demo emails: `admin.test@stockflow.local`, `manager.test@stockflow.local`,
and `employee.test@stockflow.local`. The ADMIN receives the implemented
`MANAGE_USERS` permission; the other two accounts are deliberately lower privilege.
Do not use these accounts in production.
