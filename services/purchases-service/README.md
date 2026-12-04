# StockFlowAI Purchases Service

Standalone procurement bounded context owning purchase orders, goods receipts, receipt lines, supplier returns and approval state. It has a dedicated PostgreSQL database and no ORM dependencies on CRM, Catalog or Inventory. Supplier/product snapshots are fetched over private service APIs; stock receipts/returns are applied through Inventory's idempotent internal stock endpoint.

Legacy data import is explicit and preserves IDs. Keep the public gateway route on the monolith until reconciliation and distributed retry/recovery workflows are verified.


## Import
Configure `LEGACY_PURCHASES_DB_*` with a read-only account, then preview and explicitly import:

```bash
docker compose -f infra/docker-compose.microservices.yml exec purchases-service python manage.py import_legacy_purchases --dry-run
docker compose -f infra/docker-compose.microservices.yml exec purchases-service python manage.py import_legacy_purchases
```

The importer preserves IDs for purchase orders, lines, goods receipts, receipt lines, supplier returns and return lines. Keep `/api/purchases/` on the legacy monolith until import reconciliation and distributed retry/recovery workflows are verified. No production cutover is automatic.

## Import reconciliation

After import, run the read-only row-level comparison:

```bash
docker compose -f infra/docker-compose.microservices.yml exec purchases-service python manage.py audit_legacy_purchases
```

This compares all concrete fields for purchase orders, lines, goods receipts, receipt lines, supplier returns and return lines. Keep the legacy route active if any row differs.
