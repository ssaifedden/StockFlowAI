# Microservices local infrastructure

The first migration slice runs three containers:

- `auth-db`: PostgreSQL database owned only by Auth Service.
- `auth-service`: independently runnable Django application.
- `api-gateway`: public HTTP entry point.

The gateway routes `/api/auth/*` to Auth Service. Other `/api/*` routes temporarily forward to the existing Django monolith running on the host at port 8000. This is a deliberate strangler pattern: domain routes move only after their service is implemented and its data ownership is cut over.

## Start

From the repository root, set these environment variables (use unique high-entropy values):

- `AUTH_DB_PASSWORD`
- `AUTH_DJANGO_SECRET_KEY`
- `AUTH_SERVICE_SHARED_SECRET`

Then run:

```bash
docker compose -f infra/docker-compose.microservices.yml up --build
```

The gateway is exposed at `http://localhost:8080`. Auth Service is also bound to `127.0.0.1:8001` for the host-running legacy monolith to call its internal introspection endpoint. The legacy monolith must be running on the host at port 8000 for non-auth API routes. The gateway uses `host.docker.internal` with Docker's host-gateway mapping.

## Connect the legacy API to Auth Service

Start the existing Django monolith with these environment variables set in its own `.env`:

```dotenv
AUTH_SERVICE_URL=http://localhost:8001
AUTH_SERVICE_SHARED_SECRET=<same value as AUTH_SERVICE_SHARED_SECRET for auth-service>
```

The legacy API now verifies new Auth Service tokens through the protected internal introspection endpoint. It creates/updates a minimal local user and role projection so existing business code and foreign-key relations continue to work. Permission checks use the permission claims returned by Auth Service; legacy DRF tokens still fall through to the old token authenticator.

Set the frontend API base URL to the gateway origin, for example `VITE_API_BASE_URL=http://localhost:8080/api`, so login and business API calls share one public API entry point.

## Data migration before first real login

Before using the new Auth Service with real accounts:

1. Back up the legacy auth database and provision the new service-owned database.
2. Configure `LEGACY_AUTH_DB_NAME`, `LEGACY_AUTH_DB_USER`, `LEGACY_AUTH_DB_PASSWORD`, `LEGACY_AUTH_DB_HOST` and `LEGACY_AUTH_DB_PORT` in the Compose environment. Use a read-only DB account; the default host is `host.docker.internal`.
3. Run `docker compose -f infra/docker-compose.microservices.yml exec auth-service python manage.py migrate` (the service also migrates on startup).
4. Preview the import with `docker compose -f infra/docker-compose.microservices.yml exec auth-service python manage.py import_legacy_auth_data --dry-run`.
5. Review the counts and schema, then run `docker compose -f infra/docker-compose.microservices.yml exec auth-service python manage.py import_legacy_auth_data`.
6. Confirm imported company/user/role/permission relationships and verify the legacy monolith can resolve the same company and role IDs.
7. Only then route frontend traffic through the gateway.

The import command preserves user IDs and existing Django password hashes, copies role assignments and permission grants, resets PostgreSQL identity sequences, and intentionally does not copy active DRF tokens (users must sign in again). It is an explicit operator action and is not run automatically by Docker Compose. Do not point both the legacy monolith and extracted Auth Service at the same auth tables.

## Current migration boundary

Auth Service has its own PostgreSQL database and migration history. All non-auth business domains remain in the legacy process for now. This compose file is a development migration harness, not a production deployment topology.
