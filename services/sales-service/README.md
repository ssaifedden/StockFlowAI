# StockFlowAI Sales Service

Standalone Django bounded context owning orders, invoice snapshots, invoice numbering and idempotent payments. It has a dedicated PostgreSQL database and no ORM dependencies on Catalog, CRM, Inventory or Auth.

## API
The existing routes are preserved under `/api/sales/`: orders, order confirmation/cancellation, invoices, invoice voiding, payments and invoice PDF.

Catalog and CRM references are resolved through their HTTP APIs. Inventory mutations use private machine-to-machine endpoints protected by the internal shared credential. Confirmation and cancellation use stable idempotency keys and explicit pending states so a retry can safely finish after a remote stock commit.

Configure `LEGACY_SALES_DB_*` with a read-only database account, then preview and explicitly import:

```bash
docker compose -f infra/docker-compose.microservices.yml exec sales-service python manage.py import_legacy_sales --dry-run
docker compose -f infra/docker-compose.microservices.yml exec sales-service python manage.py import_legacy_sales
```

Keep the public gateway route on the legacy monolith until the data import/reconciliation and distributed workflow verification are complete. No automated cutover is performed.

## Pending saga recovery

Order confirmation and cancellation persist explicit pending states before calling
Inventory. The `sales-saga-reconciler` Compose worker retries orders left in
`CONFIRMATION_PENDING` or `CANCELLATION_PENDING` every 15 seconds. The
Inventory operation idempotency keys make retries safe after an Inventory
commit whose response was lost. Failed orders remain pending and are logged for
operator investigation; the worker does not force a terminal status.

For a one-off/manual recovery run:

```bash
docker compose -f infra/docker-compose.microservices.yml exec sales-service python manage.py reconcile_sales_sagas --limit 100
```

## Import reconciliation

After import, run the read-only row-level comparison:

```bash
docker compose -f infra/docker-compose.microservices.yml exec sales-service python manage.py audit_legacy_sales
```

This compares all concrete fields for orders, order lines, invoice sequences, invoices, invoice lines and payments. Keep the legacy route active if any row differs.
