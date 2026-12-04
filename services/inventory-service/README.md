# StockFlowAI Inventory Service

Independent Django service owning warehouses, stock balances, stock movements, idempotent stock operations, transfers and physical stock counts. It owns its PostgreSQL database and has no Auth/Catalog ORM dependency.

## API
All original Inventory routes are preserved under `/api/inventory/`: warehouses, stock-balances, stock-movements, stock-in, stock-out, stock-out-many, stock-adjustment, low-stock, transfers and stock-counts.

Auth tokens are introspected by Auth Service. Permissions are evaluated from the token's permission claims. Product IDs remain scalar references; every new stock operation validates product ownership/active status through the Catalog Service's protected internal validation contract. No cross-service foreign keys or shared database access are used.

The legacy Inventory implementation remains the fallback until data import, reconciliation and Sales/Purchases integration are complete. Do not cut over stock mutations until the distributed workflows have been migrated and verified.

## Domain events

Inventory writes its Outbox events in the same database transaction as the stock change. The publisher worker delivers them to the shared RabbitMQ topic exchange:

- `inventory.stock_in.completed` and `inventory.stock_out.completed`: individual movements and idempotent bulk operations.
- `inventory.stock_adjustment.completed`: manual adjustments, including the signed quantity delta.
- `inventory.stock_transfer.completed`: warehouse-to-warehouse transfer snapshots.
- `inventory.stock_count.completed`: physical count snapshots with system quantity, counted quantity and variance.

Reporting consumes these events into its own eventually consistent read model. Transfers and count variances are reported separately from external stock-in/stock-out totals; the projection is not a live balance or valuation.

## Import reconciliation

After import, run the read-only row-level comparison:

```bash
docker compose -f infra/docker-compose.microservices.yml exec inventory-service python manage.py audit_legacy_inventory
```

This compares all concrete fields for warehouses, stock operations, balances, movements, transfers and physical counts. Keep the legacy route active if any row differs.
