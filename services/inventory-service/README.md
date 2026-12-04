# StockFlowAI Inventory Service

Independent Django service owning warehouses, stock balances, stock movements, idempotent stock operations, transfers and physical stock counts. It owns its PostgreSQL database and has no Auth/Catalog ORM dependency.

## API
All original Inventory routes are preserved under `/api/inventory/`: warehouses, stock-balances, stock-movements, stock-in, stock-out, stock-out-many, stock-adjustment, low-stock, transfers and stock-counts.

Auth tokens are introspected by Auth Service. Permissions are evaluated from the token's permission claims. Product IDs remain scalar references; every new stock operation validates product ownership/active status through the Catalog Service's protected internal validation contract. No cross-service foreign keys or shared database access are used.

The legacy Inventory implementation remains the fallback until data import, reconciliation and Sales/Purchases integration are complete. Do not cut over stock mutations until the distributed workflows have been migrated and verified.
