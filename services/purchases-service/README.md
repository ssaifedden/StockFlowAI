# StockFlowAI Purchases Service

Standalone procurement bounded context owning purchase orders, goods receipts, receipt lines, supplier returns and approval state. It has a dedicated PostgreSQL database and no ORM dependencies on CRM, Catalog or Inventory. Supplier/product snapshots are fetched over private service APIs; stock receipts/returns are applied through Inventory's idempotent internal stock endpoint.

Legacy data import is explicit and preserves IDs. Keep the public gateway route on the monolith until reconciliation and distributed retry/recovery workflows are verified.
