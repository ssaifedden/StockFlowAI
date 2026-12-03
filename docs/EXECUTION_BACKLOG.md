# StockFlowAI — Assistant Execution Backlog

This is the working execution checklist for the frontend, ERP integration, quality, and AI work. Items are owned by the implementation assistant and will be completed incrementally on feature branches. User review is required for local-environment validation, deployment, risky data changes, and merges.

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
- [ ] Add frontend unit/component tests; local build/typecheck verification is still required after pulling the new commits.

## Phase 2 — Core ERP screens and API integration
- [ ] Audit the actual API contracts for catalog, inventory, CRM, sales, purchases, reports, and audit.
- [ ] Build a typed API module per domain; centralize error handling and query keys.
- [ ] Implement Products and Categories list/detail/create/update flows.
- [ ] Implement Warehouses and Inventory balances/movements.
- [ ] Implement Customers and Suppliers.
- [ ] Implement Sales orders, invoices, and payments.
- [ ] Implement Purchase orders, receipts, and returns.
- [ ] Connect dashboard metrics only to verified endpoints; remove demo values when live data is available.
- [ ] Add forms, validation, filters, pagination, empty states, and responsive behavior.

## Phase 3 — Backend integration and security audit
- [ ] Re-audit company isolation and RBAC on every exposed endpoint.
- [ ] Review multi-database routing, transaction boundaries, idempotency, and cross-service workflows.
- [ ] Check API schemas, validation, error consistency, and pagination.
- [ ] Add missing regression tests for identified risks.
- [ ] Document production-only release gates (DB grants, TLS/proxy, backup/restore, secrets).
- [ ] Do not perform destructive database changes or merge without user approval.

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

Authentication foundation is now committed on `feat/frontend-foundation`: token-based Axios client, login/logout, protected workspace routes, startup token validation, authenticated user display, and Vite `/api` proxy. This is repository implementation only; it has not yet been run against the user's local Django server. Browser localStorage is used because the existing backend issues DRF tokens; plan a future HttpOnly-cookie migration before production hardening.

## Working rules
1. Work in feature branches and make small, reviewable commits.
2. Verify contracts from repository source; do not invent endpoints or response fields.
3. Never claim a local test, build, migration, or browser check passed unless its output was observed.
4. AI recommendations must be explainable and evaluated; insufficient data must be reported honestly.
5. Keep AI assistant read-only initially. Any business mutation requires Django authorization and explicit user confirmation.
6. Ask the user only for steps that require their local environment, secrets, production access, or a product decision.
7. Never merge a PR, deploy, rotate secrets, or perform destructive data operations without explicit user approval.
