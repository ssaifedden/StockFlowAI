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

## Current extraction scope

Login, logout, current-user lookup, user listing/creation and token introspection are implemented in this first extraction increment. User update/deactivation, company onboarding, role/permission administration, gateway integration, service-side token authentication adapters and the controlled data cutover remain subsequent migration tasks.

## Import reconciliation

After import, run the read-only row-level comparison:

```bash
docker compose -f infra/docker-compose.microservices.yml exec auth-service python manage.py audit_legacy_auth_data
```

This checks company, user, role, permission and RBAC join rows. Password hashes are compared as stored; token records are intentionally not imported.
