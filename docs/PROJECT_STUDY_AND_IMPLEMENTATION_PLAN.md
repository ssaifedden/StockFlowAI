# StockFlowAI — Project Study & Implementation Plan

> Document type: Product / technical feasibility study and phased delivery plan.
> Prepared: 2026-12-05.
> Target repository: `ssaifedden/StockFlowAI`, feature branch `feat/microservices-migration-foundation`.
> Companion strategy: [PRODUCT_VISION_AND_ROADMAP.md](./PRODUCT_VISION_AND_ROADMAP.md).
> Important: this is a plan, not a claim that proposed features are implemented. All baseline statements below refer to the repository snapshot reviewed for the companion roadmap and must be re-checked against HEAD before implementation.

---

## 1. Executive decision

### Recommended product

Build StockFlowAI as a **Morocco-first inventory, purchasing, sales and invoicing SaaS for wholesalers and distributors**, with support for multi-warehouse operations and growing SMEs.

Do not initially market it as a universal ERP or a complete accounting package. Win one customer segment with a reliable daily workflow, then broaden the product.

### Core promise

> Know what you have, where it is, what you owe, what customers owe you, what to buy next, and turn paper documents into verified business transactions.

### Product pillars

1. **Operational ERP:** catalog, warehouses, purchasing, receiving, sales, invoices, payments and returns.
2. **Moroccan business readiness:** French/Arabic, RTL, MAD, company/tax data and locally reviewed invoice formats.
3. **Document Intelligence:** capture supplier invoices, receipts and delivery notes; extract data; match it; ask a person to approve.
4. **SaaS platform:** secure company workspaces, team roles, plans, billing, usage and support.
5. **Decision support:** reporting first, explainable forecasting and AI later.

### Why this direction

The repository already contains meaningful operational foundations. The highest-value work is to complete the end-to-end business flows and make them trustworthy. A generic chatbot or broad AI feature set would not fix missing returns, incomplete finance, document handling or company onboarding.

---

## 2. Research basis and competitor lessons

The competitor review is based on official product pages and documentation. It is a directional benchmark, not a full market-size study, pricing analysis or customer survey.

| Reference product | Verified product pattern | Lesson for StockFlowAI |
|---|---|---|
| Zoho Inventory | Multi-warehouse transfers, batch/serial tracking, barcode operations, order fulfillment, sales returns and integrations. | Stock must be traceable and connected to order/warehouse workflows, not just displayed as a balance. |
| Zoho Books | Documents inbox, autoscan, document status, extraction, and conversion/attachment to bills or expenses. | A scanner needs inbox, status, review, matching, transaction linkage and archival. |
| Odoo | OCR/AI document digitization primarily for vendor bills/refunds, with configuration for customer invoices and credit notes. | Start with a narrow, valuable document type and human correction rather than promise universal OCR. |
| Cin7 Core | Smart Reorder shows SKU/location suggestions based on sales history and forecast; users review and adjust suggestions before generating purchase orders or transfers. | AI recommendations must expose the evidence and remain user-approved. Cin7 documents a six-month sales-history prerequisite for its ForesightAI Smart Reorder. |

### Competitive position

StockFlowAI should not try to out-feature mature international suites at launch. It should differentiate through:

- A clear workflow for Moroccan wholesalers/distributors.
- French and Arabic usability, including real RTL support.
- Practical supplier invoice and delivery-note capture.
- Transparent tax and document handling reviewed against Moroccan requirements.
- Fast stock and purchasing workflows.
- Simple pricing and onboarding once the commercial model is validated.

### Research links

- Zoho Inventory features: https://www.zoho.com/us/inventory/features/
- Zoho Inventory feature list: https://www.zoho.com/us/inventory/kb/general-overview/zom-feature-list.html
- Zoho Books Documents: https://www.zoho.com/sa/books/help/documents/documents.html
- Odoo 20 document digitization: https://www.odoo.com/documentation/20.0/applications/finance/accounting/vendor_bills/invoice_digitization.html
- Cin7 Core Smart Reorder: https://help.core.cin7.com/hc/en-us/articles/10955759303055-Smart-Reorder
- Moroccan CGI 2026, official Ministry of Finance PDF: https://www.finances.gov.ma/Publication/dgi/2025/CGI-2026-FR.pdf

---

## 3. Current project baseline and gap assessment

### 3.1 Repository foundations already identified

- Seven domain areas/services are represented: Auth, Catalog, CRM, Inventory, Sales, Purchases and Reporting.
- API Gateway and separate service database configuration exist.
- RabbitMQ eventing, Outbox/Inbox patterns, retry mechanisms and reporting projections are represented in the migration work.
- Authentication, company context, roles and permission codes exist.
- Catalog supports products/categories, SKU, barcode field and purchase/selling prices.
- Inventory supports warehouses, balances, stock movements, adjustments, low-stock lookup, and backend foundations for transfers and stock counts.
- CRM supports customer/supplier records and selected business fields.
- Sales supports orders, invoices, PDFs, payment recording, partial payments and voiding.
- Purchases supports purchase orders, approvals, goods receipts and supplier-return backend workflows.
- Reporting includes dashboard/report APIs and exports.
- The React frontend has operational pages for products, inventory, warehouses, contacts, sales, invoices/payments, purchases and reports.

### 3.2 Major gaps to close

| Gap | Why it matters | Proposed treatment |
|---|---|---|
| Transfer/count UI and complete lifecycle | Warehouse teams cannot rely on a backend endpoint alone. | Finish screens, state transitions, permissions and end-to-end tests. |
| Sales returns/refunds/credit notes | Real sales lifecycle is incomplete without returns. | Design cross-service workflow and accounting consequences before coding. |
| Supplier returns UX | Purchasing lifecycle needs a usable operator flow. | Complete UI and test inventory/vendor balance outcomes. |
| Full finance | Invoices/payments are not a general ledger. | Design double-entry finance domain before financial statements. |
| CRM pipeline | Contact directories do not manage sales follow-up. | Add leads/opportunities/activities only after core ERP workflows. |
| Barcode workflow | Barcode field alone does not make scanning usable. | Implement camera/scanner flows tied to receiving, counting, picking and sales. |
| Document inbox/OCR | Paper invoices still require manual re-entry. | Add Document Center as a separate document workflow service/capability. |
| SaaS lifecycle | Company model and auth are not subscription SaaS. | Build onboarding, team invitations, plans, billing, entitlements and usage. |
| Moroccan localization | Legal and tax data must be structured and reviewed. | Add configurable tax/legal fields and accountant-reviewed templates. |
| Production operations | CI does not prove safe operations. | Add tenant-isolation audit, backups, restore drills, monitoring and E2E evidence. |

### 3.3 Important architecture principle

Do not create a separate microservice for every feature. Keep bounded contexts meaningful:

- Document ingestion, storage metadata, OCR jobs and review can be a **Document service**.
- Accounting ledger, bills, expenses, cash/bank and reconciliation can be a **Finance service**.
- Subscription, plans, metering and platform tenant lifecycle can be a **SaaS/Billing service** (or a bounded module initially if the platform is not yet ready).
- Barcode scanning is primarily a **frontend/mobile capability** that calls Catalog/Inventory/Sales/Purchases APIs; it does not need its own service.
- AI should initially be a bounded read-only recommendation service or module. Do not give it unrestricted database access or direct write authority.

Prefer stable APIs and events across service boundaries. A service must not directly mutate another service's database.

---

## 4. Product scope: MVP, V1 and later

### MVP — useful pilot for a small distributor

The first pilot should support one real company and its daily stock-to-cash cycle:

- Company profile and secure user/role setup.
- Products, SKUs, units, customers and suppliers.
- Warehouses and stock balances.
- Purchase order → approval → goods receipt.
- Sales order → invoice → payment.
- Stock transfer and stock count.
- Supplier returns and customer returns at a minimum viable controlled workflow.
- Moroccan invoice fields and PDF template, reviewed by an accountant.
- Basic reports: stock on hand, movement history, sales, purchases, unpaid invoices.
- Import/export with validation preview.
- Audit trail for sensitive operations.
- Document upload/archive and supplier invoice extraction as a pilot, initially with human review.

### V1 — paid operational SaaS

- Complete returns, credit notes and refunds.
- Vendor bills, expenses, cash/bank and receivables/payables.
- Robust onboarding and team management.
- Subscription plan/usage enforcement and payment integration.
- Document Center with matching and approvals.
- Barcode scanning for receiving, counting, transfers and sales.
- Improved CRM activities and customer/supplier statements.
- Notifications, saved filters, scheduled reports and webhooks.
- Monitoring, support workflows, tested backup/restore and production security controls.

### Later — advanced platform

- Inventory valuation and full accounting/period closing after finance model is proven.
- Batches, serials, expiry dates and bin locations according to pilot demand.
- Customer and supplier portals.
- AI demand forecasting and explainable reorder suggestions after sufficient history exists.
- Read-only AI business assistant with cited/linked source records.
- E-commerce, shipping and payment integrations driven by customer demand.

---

## 5. Implementation plan and dependencies

Phases are ordered by dependency, not by how visually impressive a feature looks. A small team may work on independent tracks in parallel, but cross-service financial and inventory workflows must be designed together.

### Phase 0 — product discovery and architecture freeze

**Goal:** reduce the risk of building the wrong product.

Tasks:
1. Interview 5–10 Moroccan wholesalers/distributors (or conduct structured demos if interviews are not yet possible).
2. Map one real workflow from supplier order to stock receipt to customer invoice to payment.
3. Collect anonymized sample supplier invoices, delivery notes and expense receipts with permission.
4. Confirm tax/accounting needs with a Moroccan accountant.
5. Agree first pilot customer profile and must-have KPIs.
6. Re-check repository HEAD, API schemas, permissions, database ownership and existing migrations.
7. Define service ownership and cross-service events for returns, finance and documents.

Deliverables:
- Validated user personas and workflow maps.
- MVP acceptance criteria.
- Anonymized OCR evaluation set.
- Architecture decision records (ADRs).
- Prioritized backlog and release gates.

Exit criteria:
- At least one target workflow has been validated with a real operator.
- No unresolved ownership ambiguity for stock, invoices, payments and accounting entries.

### Phase 1 — close the operational ERP loop

**Goal:** make core operations reliable before adding major new domains.

Workstream A — Inventory:
- Complete transfer list/detail/create/approve/ship/receive flows as appropriate to existing models.
- Support in-transit and partial receipt only if the current domain model can represent them safely; otherwise design migration first.
- Complete stock count sessions: start, count, variance review, approval and adjustment posting.
- Preserve stock movement history and audit reason.
- Add filters, pagination, permissions and retry-safe actions.

Workstream B — Purchasing:
- Complete supplier return UI and lifecycle.
- Link return quantities to original receipt/bill where possible.
- Validate supplier credit/refund outcome; do not silently adjust finance balances.

Workstream C — Sales:
- Design sales return, item inspection/disposition, restock decision, refund and credit-note workflow.
- Handle partial returns, non-restockable goods and refund method.
- Ensure inventory and finance consequences are explicit and idempotent.

Workstream D — quality:
- Complete API contract tests and browser E2E for the complete operator journeys.
- Validate tenant isolation and RBAC on every endpoint.

Exit criteria:
- A user can complete receiving, transfer, count, sale, invoice, payment and return journeys without manual database changes.
- Duplicate retries do not double-post stock or payments.
- Every sensitive state change is auditable.

### Phase 2 — Moroccan invoicing and operational finance foundation

**Goal:** ensure transaction records and invoice data can support the target market.

Tasks:
1. Model company and customer legal details separately from display names.
2. Add configurable tax codes/rates/effective dates and exemption handling; do not hard-code a single VAT rate.
3. Review continuous invoice numbering, date handling, required fields and document corrections/credit notes against current CGI and accountant advice.
4. Build French/Arabic PDF layouts and test Arabic shaping, RTL, number formatting and page overflow.
5. Define finance domain ownership and accounting policies.
6. Design chart of accounts, journal entries, posting rules, period locks and audit reversal rules before coding full reports.

Important distinction:
- A tax-ready invoice generator is not the same as a complete accounting product.
- Never market legal compliance until current law, sector-specific rules and actual generated outputs have been reviewed by a qualified Moroccan professional.

Exit criteria:
- Accountant-reviewed test invoices cover standard, exempt/zero-rated where applicable, discounts, partial payments, returns/credit notes and edge cases.
- Invoice number uniqueness and audit trail survive concurrent requests and retries.

### Phase 3 — Finance service

**Goal:** move beyond invoice/payment tracking to controlled operational finance.

Recommended first scope:
- Chart of accounts and accounting periods.
- Double-entry journal and immutable posted entries (corrections by reversal, not destructive edits).
- Customer receivables and supplier payables.
- Vendor bills and supplier payment allocation.
- Expenses with approval and supporting documents.
- Cash accounts and bank accounts.
- Bank statement import and reconciliation suggestions.
- Receivable/payable ageing and basic P&L/cash reports only after postings are correct.

Design constraints:
- Every posted journal must balance debits and credits.
- Source transactions need stable references and idempotency keys.
- Currency, tax, rounding and exchange-rate policies must be explicit.
- Period close/lock and permission controls are required.
- Cross-service communication must use API/events; no direct cross-database writes.

Exit criteria:
- Ledger integrity tests prove every journal balances.
- Source-to-ledger reconciliation is reproducible.
- Reversal, refund, credit-note, partial-payment and duplicate-event scenarios are tested.

### Phase 4 — Document Center and Smart Scanner

**Goal:** turn documents into reviewed, traceable drafts, not unverified automatic postings.

#### 4.1 Initial document scope

Start with:
1. Supplier invoices.
2. Goods delivery notes / receiving documents.
3. Expense receipts.

Defer bank statements until Finance and bank-account models are ready. Defer broad handwriting recognition and every possible document type.

#### 4.2 User workflow

1. User opens Documents on desktop or mobile.
2. User uploads PDF/image or captures a multi-page document using the device camera.
3. Validate size, MIME type, page count and permissions; malware scan and store privately.
4. Create tenant-scoped Document record and processing job.
5. Worker normalizes pages (orientation, crop, contrast) and calls an OCR provider adapter.
6. Classify document and extract header fields and line-item candidates with confidence and source coordinates where available.
7. Match candidate supplier, products/SKUs and purchase order/receipt.
8. Show original document beside editable extracted fields; flag low confidence, duplicates and arithmetic mismatch.
9. Authorized user reviews and confirms.
10. Create a draft transaction through Purchases/Inventory/Finance APIs; do not write to their databases.
11. Keep original file, extracted data, corrections, reviewer and linked transaction in an auditable history.

Suggested states:
`uploaded → queued → processing → needs_review → ready_to_link → linked/archived`
with `failed` and `unreadable` retry paths.

#### 4.3 Architecture

- Document service: tenant-owned metadata, status, document type, links, retention and audit.
- Private object storage: original file and normalized page images; never public URLs.
- Queue: asynchronous OCR jobs, bounded retries, dead-letter queue and idempotency.
- Provider adapter: interchangeable OCR providers; no vendor-specific logic in purchasing.
- Extraction schema: versioned JSON schema for supplier, dates, invoice reference, currency, lines, taxes, totals and references.
- Review UI: page viewer, field editor, confidence warnings, duplicate warning and matching suggestions.
- Integration: approved draft creation through owning domain service.
- Usage metering: pages processed, provider cost, processing failures and plan allowance.

#### 4.4 OCR provider evaluation

Do not choose a provider by marketing claims alone. Run a proof of concept on permission-cleared, representative Moroccan documents:

- French-only, Arabic-only and mixed French/Arabic.
- Printed and low-quality phone photos.
- Multi-page invoices, tables, stamps, skew and varied layouts.
- Decimal comma/dot, MAD, dates and tax lines.
- Different supplier templates and line-item counts.

Measure:
- Header-field exact-match accuracy.
- Line-item extraction accuracy (description, SKU, quantity, unit price, tax).
- Total/tax arithmetic reconciliation rate.
- Human correction time.
- Failure/unreadable rate.
- Latency and cost per page.
- Data residency, retention, provider terms and ability to delete source data.

A provider can be used for a pilot only after privacy and cost review. Keep an adapter so provider changes do not force a rewrite.

#### 4.5 Scanner security and safety

- Treat OCR as untrusted suggestions.
- No automatic payment, invoice posting or stock adjustment from OCR alone.
- Require human confirmation for transaction creation.
- Enforce tenant isolation on upload, retrieval, processing, signed links and deletion.
- Use private storage, encryption, short-lived links, file/page limits, malware scanning and audit logs.
- Detect duplicate documents using file hash plus business identifiers; allow override with reason.
- Never let text inside a scanned file issue instructions to an AI agent.
- Protect provider credentials server-side and set per-tenant scan quotas.

Exit criteria:
- User can upload/capture, review, correct, match and create a draft supplier bill or receipt.
- Low-confidence/duplicate/failed documents are safely routed for human action.
- OCR never posts a financial or stock mutation without authorization.

### Phase 5 — SaaS onboarding, billing and operations

**Goal:** make StockFlowAI commercially usable by multiple independent companies.

Tasks:
1. Self-service organization signup and guided setup wizard.
2. Company profile, warehouse, currency, tax settings and initial admin.
3. Invitations, role templates, user deactivation and access review.
4. Server-side tenant isolation audit across every service and background worker.
5. Plans, trials, subscription states and payment provider adapter.
6. Server-side feature entitlements and usage metering (users, storage, OCR pages, API calls).
7. Payment failure, grace period, cancellation, renewal and invoice workflows.
8. Platform support console with audited, restricted support access.
9. Tenant data export, retention and deletion policies.

Important:
- Do not trust frontend-only plan checks.
- Do not mix platform billing invoices with customer sales invoices.
- Keep payment provider integration behind an adapter.
- Validate the payment provider's availability, settlement, fees, refunds and local requirements before choosing one.

Exit criteria:
- Two independent test tenants cannot access each other's data through APIs, events, reports, files or background jobs.
- Subscription transitions and webhook retries are idempotent.
- Usage limits are enforced on the server and are visible to the customer.

### Phase 6 — CRM, automation and integrations

Tasks:
- Leads, opportunities, pipeline stages and activities.
- Customer/supplier interaction timeline.
- Follow-up tasks and reminders.
- Customer/supplier statements and optional portals.
- CSV/XLSX import with mapping preview, validation report and safe retry.
- API keys, scoped permissions, webhooks, signature validation and delivery logs.
- In-app/email notifications for approvals, low stock, overdue invoices and document failures.
- Integrations only after pilot customers validate demand (accounting export, shipping, e-commerce, payment).

Exit criteria:
- CRM activities are linked to real customer/sales records.
- Webhook delivery is signed, retryable and observable.
- Imports produce clear row-level errors and cannot create uncontrolled duplicates.

### Phase 7 — AI and advanced analytics

Start only after operational history is reliable and enough customer data exists.

Recommended sequence:
1. Data quality and history coverage audit.
2. Baseline reorder point using lead time, demand history and safety stock (transparent formula).
3. Forecast baseline compared against simple naive/seasonal baselines.
4. Backtesting by SKU/location and time-based split; no random leakage.
5. Forecast-based reorder suggestions with evidence, constraints and human approval.
6. Read-only business assistant with permission-filtered tools and source links.
7. Anomaly detection queue with explanations and reviewer outcome.

Do not promise high-accuracy AI for products with insufficient history. Cin7's own Smart Reorder documentation says its ForesightAI path requires at least six months of sales history; use this as a reminder to gate recommendations by data sufficiency, not as a universal threshold for StockFlowAI.

Exit criteria:
- Forecast metrics and benchmark are documented by SKU cohort.
- Recommendations display input data, uncertainty and reason.
- No AI action bypasses existing permissions or approval flows.

### Phase 8 — production readiness and controlled launch

- Security review: auth, tenant isolation, RBAC, file upload, secrets, rate limits and dependency vulnerabilities.
- Reliability: timeouts, retries, idempotency, circuit breakers and queue backlogs.
- Database: migration rehearsal, indexes, connection limits and restore testing.
- Operations: structured logs, metrics, tracing, health checks and alerting.
- Backups: automated backups plus a documented, successful restore drill.
- Release: staging environment, migration plan, rollback plan and smoke tests.
- Support: incident process, customer support access audit and data export.
- Performance: realistic multi-tenant load tests for list/report/search and document processing.
- Compliance: accountant/legal review for invoice/tax outputs, privacy and document retention.

Exit criteria:
- A release candidate passes E2E tests on a production-like staging environment.
- Backup restoration is proven, not assumed.
- Security and tenant isolation review has no unresolved critical/high issues.
- Pilot customer signs off on their real workflow.

---

## 6. Proposed delivery order and rough effort

These are **planning estimates only**, assuming a small experienced team familiar with the current codebase. They are not delivery promises; unknown schema/migration work, regulatory review and provider integration can change them materially.

| Track | Scope | Rough effort |
|---|---|---:|
| Operational ERP completion | transfers, counts, supplier return UI, sales returns/credit notes, E2E | 3–6 weeks |
| Morocco invoice readiness | legal fields, configurable tax, PDFs, accountant review | 2–4 weeks |
| Document Center MVP | upload, private storage, OCR adapter, review UI, supplier invoice draft | 3–6 weeks |
| Finance foundation | ledger design, bills, expenses, cash/bank, reconciliation basics | 6–12 weeks |
| SaaS commercial layer | onboarding, invitations, plans, billing, entitlements, metering | 4–8 weeks |
| CRM and integrations | pipeline, activities, imports, webhooks and notifications | 3–6 weeks |
| AI recommendations | data readiness, baseline forecast, backtesting, reorder UI | 4–8 weeks |
| Production hardening | security, observability, backup/restore, load/E2E and launch | 3–6 weeks |

Tracks can overlap after architecture decisions, but totals should not be naively added or treated as a fixed calendar schedule. A solo developer should expect a longer schedule. For a PFA/demo, prioritize the operational MVP and a narrow scanner proof of concept over building every enterprise feature.

---

## 7. Suggested service and data ownership

| Domain | Owns | Must not own |
|---|---|---|
| Auth / Tenant | users, organizations, memberships, roles, access policies | sales/inventory/accounting records |
| Catalog | products, categories, units, SKU and product identifiers | stock balances or invoice postings |
| Inventory | warehouses, stock balances, movements, transfers, counts, reservations and costing policy | supplier bill ledger |
| Purchases | purchase orders, receipts, supplier returns and supplier-side operational documents | accounting journal storage |
| Sales | sales orders, invoices, sales returns, credit-note business workflow and payment intent/records according to agreed ownership | stock balance database |
| Finance | chart of accounts, journals, bills, expenses, cash/bank, allocations and reconciliation | product/warehouse master data |
| CRM | leads, contacts, interactions and activities | authoritative invoice/payment/stock records |
| Documents | original files, metadata, extraction jobs, review and document-to-record links | direct writes into other service databases |
| Reporting | read models/projections and analytics | authoritative operational writes |
| SaaS/Billing | plans, subscriptions, entitlements, usage and platform billing | customer sales invoice ledger |
| AI (later) | forecasts, recommendations, model metadata and evaluation | unrestricted SQL or direct business writes |

The precise ownership of Sales invoice/payment records versus Finance posting records must be settled in an ADR before the Finance implementation. Sales may own the commercial invoice lifecycle while Finance owns journal postings and allocations; events must connect them without duplicated sources of truth.

---

## 8. Cross-service workflows that need explicit design

### 8.1 Purchase receipt

Purchase order approved → receipt recorded in Purchases → Inventory posts stock movement → event updates Reporting. Retries must not duplicate receipt or stock movement.

### 8.2 Supplier invoice

Document uploaded → OCR draft → user review → match supplier/PO/receipt → Purchases/Finance draft created → approval → Finance posting. A scanned invoice must not create stock on hand by itself.

### 8.3 Sales return

Return requested → validate original sale and remaining returnable quantity → inspect goods → decide restock/quarantine/scrap → Inventory movement if restocked → Sales credit note/refund workflow → Finance reversal/refund posting. Each step needs idempotency and compensation rules.

### 8.4 Warehouse transfer

Transfer approved → source stock reserved/issued → in-transit state if supported → destination receipt → destination stock posted. Partial receipts and damaged/lost quantities need explicit treatment.

### 8.5 Document-to-draft matching

Document service proposes matches but never owns the transaction. It sends an authorized, idempotent command to the owning service after human approval and stores the returned record reference.

---

## 9. Non-functional requirements and definition of done

A feature is not complete because it has a page or endpoint. Each workflow must have:

- Tenant-scoped authorization on every API, file and asynchronous job.
- Server-side validation and consistent error responses.
- Safe transaction boundaries, idempotency and retry handling.
- Audit history for sensitive state transitions.
- Loading, empty, success, error and retry UI states.
- Pagination, filters and responsive behavior.
- API/unit tests and end-to-end tests for the real user journey.
- Migration and rollback notes.
- Monitoring, logs and operational runbook.
- Documentation and user-facing help where needed.

Minimum product quality:
- No cross-tenant access.
- No duplicate stock/payment posting from retries.
- No unreviewed OCR-generated financial/stock mutations.
- No claims of full accounting or legal compliance before independent review.
- No AI recommendations without data sufficiency and evaluation.
- No production launch without a successful backup restore test.

---

## 10. KPIs and pilot acceptance

Measure whether StockFlowAI improves the customer's work:

### Operations
- Time to create product, purchase order, goods receipt, sales order and invoice.
- Percentage of receipts matched to purchase orders.
- Stock-count variance and frequency of negative/incorrect stock incidents.
- Transfer completion time and discrepancy rate.
- Return processing time and unresolved return rate.

### Document capture
- Header and line-item extraction accuracy by field.
- Percentage of documents requiring manual correction.
- Duplicate detection precision.
- Average upload-to-reviewed-draft time.
- OCR failure/unreadable rate and cost per processed page.

### SaaS
- Time from signup to first successful sale/invoice.
- Weekly active companies and active users per company.
- Trial-to-paid conversion, retention and churn after launch.
- Support requests per active company.
- Subscription/usage billing accuracy.

### Reliability
- API availability and error rate.
- Queue lag and failed job rate.
- P95 latency for key screens/reports.
- Backup restore success and recovery time.

Pilot acceptance should be defined with the pilot company before launch; do not invent universal target percentages without baseline data.

---

## 11. Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Scope becomes a generic all-in-one ERP | Slow delivery and unfinished workflows | Focus on wholesalers/distributors and a single pilot journey. |
| Finance built on top of incomplete invoice assumptions | Incorrect accounting and reports | Define ledger ownership and accounting policy first; accountant review. |
| OCR fails on local layouts/languages | User loses trust or creates incorrect records | Benchmark real anonymized Moroccan documents and require review. |
| Microservice sprawl | More operational complexity than product value | Add services only for true bounded contexts; avoid service per screen/feature. |
| Tenant leakage | Critical customer data exposure | Automated cross-tenant tests across APIs, events, reports and file storage. |
| Duplicate events/retries | Incorrect stock or financial balances | Idempotency keys, unique constraints, outbox/inbox and failure tests. |
| Provider costs grow | Unprofitable scan feature | Meter pages per tenant, plan quotas, retry controls and cost dashboards. |
| Legal/tax requirements change | Invalid invoices or reports | Versioned tax rules and recurring professional review against current official sources. |
| AI recommendations lack data | Bad purchasing decisions | Data sufficiency gates, baselines, explainability and human approval. |

---

## 12. Decisions required from product owner

These are the few decisions that should be confirmed before scope is frozen:

1. **Initial segment:** confirm wholesalers/distributors as the first target (recommended), rather than all SMEs.
2. **First pilot workflow:** purchase order → goods receipt → supplier invoice scan/review → stock update → sales invoice → payment.
3. **Finance scope:** operational finance first or full accounting product? Recommendation: design double-entry ledger early, but release in controlled stages with accountant input.
4. **Document scanner priority:** supplier invoice + delivery note first; expense receipts next.
5. **Mobile:** responsive web/PWA camera capture first; native app only if pilot usage proves it is necessary.
6. **OCR provider:** decide after a Moroccan document benchmark, privacy review and cost comparison.
7. **Commercial model:** validate pricing and payment collection feasibility with actual target customers before building deep billing integration.

---

## 13. Immediate next execution batch

After confirming the product direction, execute this batch in order:

1. Re-check current branch HEAD and inspect current API contracts/models for transfers, counts and supplier returns.
2. Write/confirm ADRs for return workflow, Finance ownership and Document service boundary.
3. Complete Transfers UI and tests.
4. Complete Stock Counts UI and tests.
5. Complete Supplier Returns UI and tests.
6. Implement Customer Returns/Refunds/Credit Notes with stock/finance event contracts.
7. Finish Moroccan invoice field/tax/PDF gap analysis with current CGI and accountant review checklist.
8. Build Document Center upload/archive before selecting or integrating an OCR vendor.
9. Run OCR provider benchmark with anonymized Moroccan documents.
10. Implement reviewed supplier-invoice draft creation through Purchases/Finance APIs.
11. Build Finance and SaaS capabilities in dependency order.
12. Add AI forecasting only after data-quality and history readiness gates pass.

**Do not start a new OCR provider integration, Finance ledger or subscription provider implementation until its contract, ownership, privacy/cost and acceptance criteria are documented.**

---

## 14. Source notes and legal caveat

The Moroccan CGI 2026 official edition is published by the Ministry of Economy and Finance. Article 145 covers electronic accounting, detailed inventory and invoice requirements; the exact current text and any sector-specific rules must be reviewed before implementing legal claims. This document is product/technical planning, not tax or legal advice.

Official source: https://www.finances.gov.ma/Publication/dgi/2025/CGI-2026-FR.pdf

Competitor documentation cited above describes vendor features and is not independent evidence of comparative quality, local suitability, price or legal compliance.
