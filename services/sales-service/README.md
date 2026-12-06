# StockFlowAI Sales Service

Standalone Django bounded context owning orders, invoice snapshots, invoice numbering and idempotent payments. It has a dedicated PostgreSQL database and no ORM dependencies on Catalog, CRM, Inventory or Auth.

## API
The existing routes are preserved under `/api/sales/`: orders, order confirmation/cancellation, invoices, invoice voiding, payments and invoice PDF.

**VAT.** Invoice lines snapshot the catalogue VAT rate; the order discount is spread over the lines and VAT is charged on the net amount. Invoices carry `subtotal` and `discount` (excl. VAT), `tax_total`, `total` (incl. VAT, settled by payments) and a `tax_breakdown` per rate. The PDF reads the seller identity from the Auth company profile.

Catalog and CRM references are resolved through their HTTP APIs. Inventory mutations use private machine-to-machine endpoints protected by the internal shared credential. Confirmation and cancellation are durable local Sagas. Each workflow writes a SagaExecution and SagaStep in the Sales database before calling Inventory, records attempts and lease expiry, and uses stable Inventory idempotency keys. A background worker resumes due or lease-expired Sagas after process crashes or ambiguous remote timeouts. A completed Saga and the Sales status/outbox event are committed locally.

Configure `LEGACY_SALES_DB_*` with a read-only database account, then preview and explicitly import:

```bash
docker compose -f infra/docker-compose.microservices.yml exec sales-service python manage.py import_legacy_sales --dry-run
docker compose -f infra/docker-compose.microservices.yml exec sales-service python manage.py import_legacy_sales
```

Keep the public gateway route on the legacy monolith until the data import/reconciliation and distributed workflow verification are complete. No automated cutover is performed.

## Pending saga recovery

Order confirmation and cancellation persist a SagaExecution and its Inventory SagaStep before making the remote call. The `sales-saga-reconciler` runs `process_sales_sagas --loop` every 15 seconds. It processes PENDING/RETRY executions and reclaims RUNNING executions after their lease expires. Retries use exponential backoff, a bounded attempt count (12), and the same Inventory idempotency key. Terminal failures remain visible in `saga_executions` with the last error for operator review; the worker never invents a successful business status.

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
