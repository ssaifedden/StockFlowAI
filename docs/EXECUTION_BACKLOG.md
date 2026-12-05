# StockFlowAI — Assistant Execution Backlog

This is the working execution checklist for the frontend, ERP integration, quality, and AI work. Items are owned by the implementation assistant and will be completed incrementally on feature branches. User review is required for local-environment validation, deployment, risky data changes, and merges.

## Product strategy reference

See [`PRODUCT_VISION_AND_ROADMAP.md`](./PRODUCT_VISION_AND_ROADMAP.md) for the competitive gap analysis, verified product baseline, Document Center and smart scanner proposal, Moroccan localization, SaaS capabilities, and prioritized professional roadmap. This is product direction; planned items are not represented as implemented.

## Phase 0 — Repository safety and baseline
- [x] Inspect the existing frontend shell and verified Django authentication contract.
- [x] Confirm the frontend is a separate feature branch; do not merge backend PRs.
- [ ] Reconcile local and remote dependency manifests/lockfile after the user's local React Router security upgrade.
- [ ] Keep the backend PR #2 separate and unmerged pending explicit approval.

## Phase 1 — Frontend foundation
- [x] Implement typed Axios API client with the verified DRF `Token` authorization scheme.
- [x] Implement login/logout and session restoration using the existing Django endpoints.
- [x] Add protected routing, login UI, loading/error states, and logout controls.
- [x] Replace hard-coded identity labels with authenticated user data; never infer roles from client data.
- [x] Document local setup, environment variables, and authentication behavior.
- [x] Add a centralized, endpoint-accurate generic API service for Catalog, Inventory, CRM, Sales, Purchases, and Reports.
- [x] Document the verified frontend API route map, known permissions, filters, workflow actions, and integration caveats.
- [ ] Add frontend unit/component tests; local build/typecheck verification is still required after pulling the new commits.
- [ ] Validate the new API service module with local TypeScript checks and live Django integration.

## Phase 2 — Core ERP screens and API integration
- [x] Audit URL routing and initial permission/filter behavior for catalog, inventory, CRM, sales, purchases, and reports.
- [ ] Audit exact serializer request/response schemas and pagination envelopes before building domain forms.
- [ ] Build a typed API module per domain; centralize error handling and query keys.
- [ ] Implement Products and Categories list/detail/create/update flows.
- [ ] Implement Warehouses and Inventory balances/movements.
- [ ] Implement Customers and Suppliers.
- [ ] Implement Sales orders, invoices, and payments.
- [ ] Implement Purchase orders, receipts, and returns. (Orders and receiving UI exist; supplier-return operator workflow still needs receipt-item selection, approval/cancel UX, and end-to-end validation.)
- [ ] Connect dashboard metrics only to verified endpoints; remove demo values when live data is available.
- [x] Align dashboard metrics and nullable sections with the Reporting microservice event-projection contract; do not display unsupported live-stock valuation fields.
- [x] Improve Reports page diagnostics with per-section HTTP/permission/service errors, targeted retries, and timezone-safe local date filters.
- [x] Improve dashboard diagnostics with actionable HTTP status messages and timezone-safe date boundaries.
- [x] Add client-side duplicate-SKU and non-negative price validation to product create/edit flows (backend remains authoritative).
- [x] Use local calendar dates for generated sales and purchase order numbers and purchase-order date defaults.
- [ ] Finish forms, validation, filters, pagination, empty states, and responsive behavior across all domain screens; current transfer/count forms include client validation and empty/history states.

## Phase 3 — Backend integration and security audit
- [ ] Re-audit company isolation and RBAC on every exposed endpoint.
- [ ] Review multi-database routing, transaction boundaries, idempotency, and cross-service workflows.
- [ ] Check API schemas, validation, error consistency, and pagination.
- [ ] Add missing regression tests for identified risks.
- [ ] Document production-only release gates (DB grants, TLS/proxy, backup/restore, secrets).
- [ ] Do not perform destructive database changes or merge without user approval.

## Document Center — DOC-01 capture and archive
- [x] Add a separate Document Service with its own PostgreSQL database and private file volume.
- [x] Add tenant-scoped upload, list, detail, authenticated download, and archive endpoints.
- [x] Validate PDF/PNG/JPEG file signatures, enforce upload size limits, and reject same-company duplicate checksums.
- [x] Add Auth Service permission codes and gateway routing for document access.
- [x] Add the Documents frontend inbox and upload form.
- [ ] Run Compose, migration, security, API, and browser validation on the current branch.
- [ ] DOC-02: evaluate OCR providers against permission-cleared Moroccan documents before implementing extraction.

**Boundary:** DOC-01 stores originals only. OCR, AI extraction, confidence scoring, field review, matching, and transaction creation are not implemented.

## Phase 4 — AI foundation
- [ ] Audit data readiness and history coverage before selecting models.
- [ ] Define AI service boundaries and secure Django-to-AI service contract.
- [ ] Build baseline stock-demand forecasting with temporal validation and naive benchmark.
- [ ] Build explainable replenishment recommendations from forecast, on-hand stock, safety stock, and lead time.
- [ ] Build sales forecasting with actual-vs-predicted evaluation.
- [ ] Design read-only, permission-filtered business assistant tools; no unrestricted SQL or direct writes.
- [ ] Add business insights and anomaly detection only when data quality supports them.
- [ ] Record model version, data window, evaluation metrics, limitations, and rollback path.

## Phase 5 — Delivery readiness
- [ ] Add CI checks for backend and frontend.
- [ ] Create reproducible development setup and architecture/API documentation.
- [ ] Prepare demo seed data only if safe and clearly separated from real data.
- [ ] Prepare PFA demo flow and known-limitations list.
- [ ] Produce final review report with completed work, test evidence, blockers, and remaining user actions.

### Phase 1 implementation note

Authentication foundation is committed on `feat/frontend-foundation`: token-based Axios client, login/logout, protected workspace routes, startup token validation, authenticated user display, and Vite `/api` proxy. Expired/invalid API sessions now trigger a centralized unauthorized event and route back to login. Dashboard date and user initials are dynamic, and unknown routes return to the overview. A generic domain API service and verified endpoint map have also been added. These are repository changes only; local typecheck/build and live Django integration are still pending. Browser localStorage is used because the existing backend issues DRF tokens; plan a future HttpOnly-cookie migration before production hardening.

## Working rules
1. Work in feature branches and make small, reviewable commits.
2. Verify contracts from repository source; do not invent endpoints or response fields.
3. Never claim a local test, build, migration, or browser check passed unless its output was observed.
4. AI recommendations must be explainable and evaluated; insufficient data must be reported honestly.
5. Keep AI assistant read-only initially. Any business mutation requires Django authorization and explicit user confirmation.
6. Ask the user only for steps that require their local environment, secrets, production access, or a product decision.
7. Never merge a PR, deploy, rotate secrets, or perform destructive data operations without explicit user approval.
