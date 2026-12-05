# StockFlowAI Production Security and Operations Runbook

Last reviewed: 2026-12-03

> **Historical:** this runbook was written for the retired monolith (`config/settings.py`, available at git tag `legacy-monolith-final`). Its principles (TLS at the proxy, secure cookies, HSTS, explicit hosts, per-database credentials, least-privilege roles, tested backups) apply to every microservice, but the per-service production settings have not been hardened yet — see PROJECT_REFERENCE.md section 7.

This document describes the production configuration and operational checks for the six-database Django deployment. It is a runbook, not evidence that a production environment has already been provisioned or tested.

## 1. Environment separation

Use `DJANGO_ENV=development` for local development. Production must use `DJANGO_ENV=production`.

Production settings now fail at startup unless all of the following are true:

- `DJANGO_DEBUG=False`.
- `DJANGO_ALLOWED_HOSTS` contains explicit hostnames and does not contain `*`.
- HTTPS redirect, secure session cookies, and secure CSRF cookies are enabled.
- HSTS is configured for at least 3600 seconds.
- `DJANGO_SECRET_KEY` is not the example placeholder and contains at least 50 characters.
- All six database names are set and distinct.
- Each database alias has its own `DB_USER_<ALIAS>` and `DB_PASSWORD_<ALIAS>` values.

Required aliases: `AUTH`, `CATALOG`, `INVENTORY`, `CRM`, `SALES`, and `PURCHASES`.

Never commit a real `.env`, production secret, database password, or backup file. Store secrets in the deployment platform's secret manager or protected environment configuration. Rotate any credential that has ever been committed or exposed.

## 2. Required production environment

Set these values in the production environment (values below are examples, not real credentials):

```dotenv
DJANGO_ENV=production
DJANGO_DEBUG=False
DJANGO_SECRET_KEY=<unique-random-secret-at-least-50-characters>
DJANGO_ALLOWED_HOSTS=api.example.com
DJANGO_SECURE_SSL_REDIRECT=True
DJANGO_SESSION_COOKIE_SECURE=True
DJANGO_CSRF_COOKIE_SECURE=True
DJANGO_SECURE_HSTS_SECONDS=3600
DJANGO_SECURE_HSTS_INCLUDE_SUBDOMAINS=False
DJANGO_SECURE_HSTS_PRELOAD=False
DJANGO_CSRF_TRUSTED_ORIGINS=https://app.example.com

DB_NAME_AUTH=stockflow_auth
DB_NAME_CATALOG=stockflow_catalog
DB_NAME_INVENTORY=stockflow_inventory
DB_NAME_CRM=stockflow_crm
DB_NAME_SALES=stockflow_sales
DB_NAME_PURCHASES=stockflow_purchases

DB_USER_AUTH=<auth-runtime-role>
DB_PASSWORD_AUTH=<auth-password>
DB_USER_CATALOG=<catalog-runtime-role>
DB_PASSWORD_CATALOG=<catalog-password>
DB_USER_INVENTORY=<inventory-runtime-role>
DB_PASSWORD_INVENTORY=<inventory-password>
DB_USER_CRM=<crm-runtime-role>
DB_PASSWORD_CRM=<crm-password>
DB_USER_SALES=<sales-runtime-role>
DB_PASSWORD_SALES=<sales-password>
DB_USER_PURCHASES=<purchases-runtime-role>
DB_PASSWORD_PURCHASES=<purchases-password>

DB_HOST=<private-postgresql-host>
DB_PORT=5432
```

The shared `DB_USER` / `DB_PASSWORD` fallback remains for development and tests. Production startup rejects missing alias-specific credentials.

### TLS termination and reverse proxies

Prefer TLS at a trusted load balancer/reverse proxy and allow only that proxy to reach Django. If Django must recognize the proxy's HTTPS indication, set `DJANGO_TRUST_PROXY_SSL_HEADER=True` only when the proxy removes any client-supplied `X-Forwarded-Proto` header and writes its own trusted value. Never trust this header from arbitrary clients.

Start with HSTS only after HTTPS is confirmed end-to-end. Increase `DJANGO_SECURE_HSTS_SECONDS` to 31536000 only after verifying the domain's HTTPS behavior. Enable include-subdomains or preload only if every affected subdomain is HTTPS-ready and the organization accepts the long-lived browser policy.

Configure the web server to reject unknown Host headers, terminate TLS correctly, avoid exposing Django's development server, and serve collected static files. Do not execute uploaded media as code.

## 3. PostgreSQL least privilege

Use a separate PostgreSQL login role for each database alias. Do not use the PostgreSQL superuser as the application runtime account.

At minimum:
- Restrict network access to the application and approved administration hosts.
- Grant each runtime role CONNECT only to its own service database.
- Grant schema USAGE and only the table/sequence privileges required by that service.
- Do not grant SUPERUSER, CREATEDB, or CREATEROLE to runtime roles.
- Keep schema migration privileges separate from normal application runtime privileges where the deployment process permits it.
- Keep database credentials in a secret manager; do not put passwords in SQL files, command history, or source control.

The Django settings support per-alias runtime credentials. Provisioning PostgreSQL roles and grants is an infrastructure task and must be performed and reviewed on the actual PostgreSQL server.

## 4. Pre-deployment checks

Run these commands using the production environment variables and production settings, not the local development `.env`:

```powershell
python manage.py check --deploy
python manage.py check
python manage.py showmigrations
python manage.py makemigrations --check --dry-run
```

Apply migrations explicitly to all six aliases during a controlled deployment:

```powershell
python manage.py migrate --database default
python manage.py migrate --database catalog
python manage.py migrate --database inventory
python manage.py migrate --database crm
python manage.py migrate --database sales
python manage.py migrate --database purchases
```

Then verify the live deployment's liveness/readiness endpoints and exercise authenticated smoke tests for each service. Do not run production data-changing tests against the live database.

## 5. Six-database backup

A backup must include all six databases. Because workflows can write to more than one database and the databases do not share a distributed transaction, six sequential dumps are not automatically one globally consistent snapshot.

For a consistency-sensitive backup:
1. Put the application into maintenance/read-only mode or otherwise quiesce business writes.
2. Confirm no in-flight sales/purchase/inventory saga is being processed.
3. Run the dumps from a secured backup host with PostgreSQL client tools installed.
4. Encrypt the resulting files, transfer them to access-controlled off-site storage, and apply retention policy.
5. Record the backup timestamp, application commit, and database names.

PowerShell example (expects the production DB environment variables above to be present):

```powershell
$ErrorActionPreference = "Stop"
$backupDir = Join-Path (Get-Location) ("stockflow-backup-" + (Get-Date -Format "yyyyMMdd-HHmmss"))
New-Item -ItemType Directory -Path $backupDir | Out-Null

$aliases = @("AUTH", "CATALOG", "INVENTORY", "CRM", "SALES", "PURCHASES")
foreach ($alias in $aliases) {
    $dbName = [Environment]::GetEnvironmentVariable("DB_NAME_$alias")
    $dbUser = [Environment]::GetEnvironmentVariable("DB_USER_$alias")
    $dbPassword = [Environment]::GetEnvironmentVariable("DB_PASSWORD_$alias")
    if (-not $dbName -or -not $dbUser -or -not $dbPassword) {
        throw "Missing database configuration for $alias"
    }

    $env:PGPASSWORD = $dbPassword
    $file = Join-Path $backupDir ("stockflow-" + $alias.ToLower() + ".dump")
    & pg_dump --format=custom --no-owner --host $env:DB_HOST --port $env:DB_PORT --username $dbUser --dbname $dbName --file $file
    if ($LASTEXITCODE -ne 0) {
        throw "pg_dump failed for $alias"
    }
}
Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue
Write-Host "Six database dumps created in $backupDir"
```

Protect the backup directory immediately. The example does not encrypt the files or upload them off-site; those controls must be provided by the operational environment.

## 6. Restore validation

Never test restore by overwriting production. Restore into an isolated staging PostgreSQL environment with six empty databases and credentials appropriate for staging.

For each dump, set the corresponding alias password and restore:

```powershell
$ErrorActionPreference = "Stop"
$backupDir = "<path-to-backup-directory>"
$aliases = @("AUTH", "CATALOG", "INVENTORY", "CRM", "SALES", "PURCHASES")

foreach ($alias in $aliases) {
    $dbName = [Environment]::GetEnvironmentVariable("DB_NAME_$alias")
    $dbUser = [Environment]::GetEnvironmentVariable("DB_USER_$alias")
    $env:PGPASSWORD = [Environment]::GetEnvironmentVariable("DB_PASSWORD_$alias")
    $file = Join-Path $backupDir ("stockflow-" + $alias.ToLower() + ".dump")

    & pg_restore --exit-on-error --no-owner --host $env:DB_HOST --port $env:DB_PORT --username $dbUser --dbname $dbName $file
    if ($LASTEXITCODE -ne 0) {
        throw "pg_restore failed for $alias"
    }
}
Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue
```

After restore:
- Confirm all six databases are reachable.
- Run `python manage.py audit_multidb_integrity`.
- Run read-only business smoke tests in staging.
- Verify login, company scoping, stock balances/movements, invoices/payments, purchase receipts/returns, reports, and audit events.
- Record restore duration and any data-loss window.

A backup is not considered operationally validated until a staging restore has succeeded. No restore test has been performed as part of this code review.

## 7. Monitoring and operational controls

- Run the app behind a production WSGI/ASGI server; never use `runserver` in production.
- Monitor application exceptions, database connection failures, 5xx rates, disk space, and backup job results.
- Restrict access to logs because audit events contain user identifiers, paths, IP addresses, and user-agent strings.
- Alert on readiness failures across any of the six databases.
- Define and test incident response, credential rotation, retention, and restore ownership.
- Review abandoned pending saga states and reconcile them with idempotency records before resuming writes after an incident.

## 8. Scope and evidence

The repository contains a six-database integrity audit and tenant-isolation tests. The project owner has reported 230/230 Django tests passing, 42/42 integrity checks passing, and no pending migrations on the development environment.

These results do not prove that production TLS, PostgreSQL privileges, secret storage, backups, or restore procedures are correctly configured. Those must be verified in the target infrastructure.
