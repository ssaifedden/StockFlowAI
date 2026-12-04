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
