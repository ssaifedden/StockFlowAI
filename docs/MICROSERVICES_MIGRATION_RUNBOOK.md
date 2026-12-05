# StockFlowAI Microservices Migration & Cutover Runbook

> Status (2026-12-05): the monolith code and the gateway fallback were removed from the main line; the code is preserved at git tag `legacy-monolith-final`. This runbook remains the procedure for importing data from the legacy PostgreSQL databases into the services. If a parallel run is needed during a real cutover, run the monolith from that tag. This runbook is not evidence that data has already been migrated.

## 1. Preconditions and safety

1. Schedule a maintenance window and announce the expected write freeze.
2. Take and verify restorable backups of the legacy PostgreSQL database and every target service database.
3. Confirm each `LEGACY_*_DB_*` connection uses a read-only database role. Never run import commands with a source account that can modify the legacy database.
4. Provision unique credentials and databases for Auth, Catalog, CRM, Inventory, Sales, Purchases and Reporting. Do not share one database between services.
5. Set all required service secrets, RabbitMQ credentials and database passwords. Keep secrets out of Git and browser bundles.
6. Freeze writes on the legacy system (run from tag `legacy-monolith-final` if it is still needed) before taking the source snapshot.
7. Verify every service health endpoint and apply each service's migrations before importing data.

## 2. Import sequence

Use the same frozen source snapshot throughout the import. The commands below are previews first; inspect their counts before executing the write form.

| Order | Service | Preview | Import |
|---|---|---|---|
| 1 | Auth | `docker compose -f infra/docker-compose.microservices.yml exec auth-service python manage.py import_legacy_auth_data --dry-run` | Same command without `--dry-run` |
| 2 | Catalog | `docker compose -f infra/docker-compose.microservices.yml exec catalog-service python manage.py import_legacy_catalog --dry-run` | Same command without `--dry-run` |
| 3 | CRM | `docker compose -f infra/docker-compose.microservices.yml exec crm-service python manage.py import_legacy_crm --dry-run` | Same command without `--dry-run` |
| 4 | Inventory | `docker compose -f infra/docker-compose.microservices.yml exec inventory-service python manage.py import_legacy_inventory --dry-run` | Same command without `--dry-run` |
| 5 | Sales | `docker compose -f infra/docker-compose.microservices.yml exec sales-service python manage.py import_legacy_sales --dry-run` | Same command without `--dry-run` |
| 6 | Purchases | `docker compose -f infra/docker-compose.microservices.yml exec purchases-service python manage.py import_legacy_purchases --dry-run` | Same command without `--dry-run` |

The exact tables and columns expected by each importer must match the deployed legacy schema. A failed preview is a stop condition; do not try to work around it by changing the source schema during the migration window.

Auth import preserves password hashes but intentionally does not copy DRF tokens; users must authenticate again after an eventual Auth cutover.

## 3. Reconciliation gates

- Catalog: run `python manage.py audit_legacy_catalog` inside `catalog-service`. It compares source and target IDs and every concrete field for categories and products.
- CRM: run `python manage.py audit_legacy_crm` inside `crm-service`. It compares source and target IDs and every concrete field for customers and suppliers.
- Auth, Inventory, Sales and Purchases: run `audit_legacy_auth_data`, `audit_legacy_inventory`, `audit_legacy_sales` and `audit_legacy_purchases` respectively. These compare source/target primary keys and every concrete model field. Do not treat matching counts as proof of data equality.
- Verify scalar cross-service references (company, product, customer, supplier, warehouse and user IDs) against the owning service. Cross-database IDs are not foreign keys and require explicit integrity checks.
- Verify invoice numbering, payment history, inventory balances/movements, purchase receipts/returns and audit timestamps with domain-specific checks.
- Reporting is an event-derived read model. A complete historical event backfill/rebuild and projection reconciliation procedure is still required; an empty or partially populated Reporting database is not a completed migration.

Any missing, extra or mismatched record is a stop condition. Resolve and rerun reconciliation before routing writes to the extracted service.

## 4. Eventing and distributed workflows

1. Confirm the Outbox migrations have been applied to every service database that installs the eventing app.
2. Confirm Outbox publisher workers and the Reporting consumer are healthy and RabbitMQ queues are durable.
3. Verify retry queues, dead-letter queues, Inbox idempotency and manual Outbox replay procedures.
4. Exercise Sales confirmation/cancellation and Purchases receipt/return workflows against Inventory with idempotency keys.
5. Inspect pending saga states and dead-lettered events. Do not manually mark pending operations complete to silence an alert.
6. Export a trusted immutable JSONL snapshot from the durable `stockflow.events.archive` queue (or another authoritative event archive), preserving the original event UUID, type, timestamp and payload. Run `python manage.py import_reporting_event_archive <archive.jsonl>` first (dry-run), review counts, then rerun with `--commit`. The importer only accepts Sales/Purchases/Inventory envelopes with tenant IDs and timezone-aware timestamps; it is idempotent and additive. Back up Reporting first.
7. Reconcile imported facts and report outputs against an independently approved source. If the legacy system never recorded historical domain events, do not fabricate them from current-state tables; agree on an explicitly labeled baseline snapshot or accept a documented historical reporting gap.

## 5. Gateway cutover gates

A service path may move from the legacy monolith to its extracted service only after all of the following are true:

- schema migrations and data import completed from the approved snapshot;
- row-level reconciliation passed, including tenant ownership and scalar cross-service references;
- API contract and permission parity verified against the existing frontend;
- service-to-service workflows and failure recovery verified;
- reporting projections and exports have an agreed owner and validated output;
- frontend smoke/E2E checks pass through the gateway;
- monitoring, logs, backups, rollback procedure and on-call ownership are ready;
- the team has approved the write-freeze, final delta sync and route-switch plan.

Switch one bounded context at a time. Keep a documented rollback route to the legacy implementation. Do not dual-write to both databases unless a separately reviewed consistency protocol is implemented.

## 6. Current known gaps

- Exact row-level reconciliation commands cover Auth, Catalog, CRM, Inventory, Sales and Purchases.

- Reporting now provides a dry-run-first, idempotent JSONL archive importer (`import_reporting_event_archive`). The durable RabbitMQ archive queue captures events only after its binding is active; it cannot recreate pre-existing legacy history. A trusted archive export, dry-run review, controlled import, and projection reconciliation are still required. The importer is additive and does not reset an existing projection.
- AI Service is documented as a proposal/roadmap; no AI microservice is implemented.
- Sales, Inventory-movement and Purchases Excel export endpoints have been extracted into Reporting and read only Reporting's event-fact database. The Inventory workbook is a movement ledger, not a live balance/valuation report. Historical completeness remains dependent on event backfill.
- A static frontend route audit confirms that ERP calls are centralized in `frontend/src/lib/erpApi.ts` and authentication calls use the extracted Auth endpoints. The stale session-validation type/path reference was corrected. This is route-level source inspection only; live gateway integration, role-based smoke tests and full end-to-end verification remain outstanding.
- The legacy gateway fallback must remain until all domain cutover gates pass.

## 7. Completion rule

StockFlowAI may be described as fully migrated to microservices only after every required domain has an independently owned database, the frontend reaches those services through the gateway, legacy data is reconciled, distributed workflows and reporting are verified, and the legacy fallback is no longer needed. Until then, describe the architecture as an in-progress microservices extraction with a retained monolith fallback.
