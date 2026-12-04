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

The gateway is exposed at `http://localhost:8080`. The legacy monolith must be running on the host at port 8000 for non-auth API routes. The gateway uses `host.docker.internal` with Docker's host-gateway mapping.

Before using the new Auth Service with real accounts, perform a reviewed backup and data migration from the current auth database. The compose stack creates a fresh isolated auth database; it does not automatically copy legacy users, company records, role grants or tokens. Do not point both the legacy monolith and extracted Auth Service at the same auth tables.

## Current migration boundary

Auth Service has its own PostgreSQL database and migration history. All non-auth business domains remain in the legacy process for now. This compose file is a development migration harness, not a production deployment topology.
