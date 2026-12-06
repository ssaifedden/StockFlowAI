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
- `GET /api/auth/company/` — the user's company profile; `PATCH` requires `MANAGE_COMPANY` (ICE must be 15 digits).
- `GET /api/auth/internal/company/{id}/` — company identity for other services (`X-Service-Token`, not exposed by the gateway).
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


## Demo company and accounts

After the Auth service is healthy, create the fictional demo company
**Zellige Tech Distribution SARL** and its three accounts. From the repository root:

```powershell
docker compose --env-file .env -f infra/docker-compose.microservices.yml exec -T auth-service python manage.py seed_demo_company > test-users-credentials.txt
```

| Account | Role | Access |
|---|---|---|
| `yassine.amrani@zellige-tech.test` | ADMIN | everything, including users and the audit trail |
| `salma.bennani@zellige-tech.test` | MANAGER | sales, purchasing, stock, documents, reports; no user management, invoice voiding or audit trail |
| `omar.idrissi@zellige-tech.test` | EMPLOYEE | warehouse and sales desk: view data, move stock, receive purchases, create sales orders, upload documents |

Passwords are random and printed once; the output file is ignored by git. A re-run
creates no duplicates and leaves passwords unchanged; `--reset-passwords` rotates
them. Role permissions are re-synchronised on every run. Then fill the company with
90 days of activity: `python scripts/demo/seed_demo.py` (see `scripts/demo/README.md`).
Local demonstration only: do not use these accounts in production.
