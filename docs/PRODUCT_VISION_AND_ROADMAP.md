# StockFlowAI — Product Vision, Competitive Gap Analysis & Professional SaaS Roadmap

> Status: Product strategy / proposed roadmap. This document separates verified repository capabilities from proposed work. It is not a claim that planned features are implemented or production-ready.
> Repository baseline reviewed: `feat/microservices-migration-foundation` at `d58d2c440bc6c91645737cea4de29582fefb1a0c`.
> Research reviewed: 2026-12-05.

## 1. Product direction

**Vision:** StockFlowAI should become a practical, reliable, Arabic/French-friendly business operations SaaS for Moroccan small and medium businesses, wholesalers, distributors, and multi-warehouse operators.

The product should help a company run the complete operational cycle:

1. Maintain products, prices, suppliers, customers, and warehouses.
2. Purchase goods, receive them, and control stock.
3. Sell goods, issue invoices, collect payments, and handle returns.
4. Understand costs, margins, cash, receivables, and payables.
5. Capture documents and turn them into reviewed business records.
6. Use AI to explain performance and recommend actions from trusted company data.

The goal is **not** to copy Odoo or Zoho feature-for-feature. The opportunity is a simpler, focused product with strong Moroccan business localization, fast inventory workflows, document capture, and trustworthy business intelligence.

### Target users to validate

- Wholesalers and distributors with several warehouses.
- Retail and B2B businesses managing many SKUs.
- Small importers and trading companies.
- Service/commerce SMEs needing purchasing, invoicing, and expense control.

Start by serving one or two segments exceptionally well. Do not try to satisfy every industry in the first release.

## 2. Competitive product observations

These are product observations from official product/documentation pages, not a complete feature-by-feature benchmark or an endorsement.

| Product | Relevant capability observed | What StockFlowAI should learn |
|---|---|---|
| Zoho Inventory | Multi-warehouse transfers, barcode scanning, serial/batch tracking, sales returns, vendor/customer workflows and integrations. | Make warehouse and item operations fast; support traceability and returns, not just quantity balances. |
| Zoho Books | A Documents inbox can autoscan uploaded/emailed receipts and bills, extract fields, and let users turn documents into transactions. | Build a document inbox with status, extraction, review, matching, and transaction creation. |
| Odoo | OCR/AI digitization can populate vendor bills and, with configuration, customer invoices and credit notes. | Treat scanning as a workflow connected to accounting, not as a standalone OCR demo. |
| Cin7 | Forecast-based smart reorder suggests what, how much, and when to replenish, with supporting sales/stock context. | Recommendations must show their evidence and allow a person to review before generating a purchase order or transfer. |

**Product lesson:** Leading tools connect data to a workflow. A barcode scan should add an item to a transaction; a scanned supplier bill should become a reviewed draft bill; a forecast should explain a suggested reorder. StockFlowAI should do the same while keeping the interface focused.

## 3. Current StockFlowAI baseline — verified repository snapshot

### Existing foundations

- Seven domain services are represented in the repository: Auth, Catalog, CRM, Inventory, Sales, Purchases, and Reporting.
- An API Gateway and separate service database configuration are present.
- RabbitMQ eventing, transactional Outbox/Inbox patterns, retries, and reporting projections are implemented in the migration work.
- Authentication, company context, roles, and permission codes exist.
- Catalog supports categories, products, SKU, barcode field, and purchase/selling prices.
- Inventory supports warehouses, stock balances, stock in/out, adjustments, movements, low-stock lookup, transfer and stock-count backend models/endpoints.
- CRM supports customers and suppliers with contact information and selected business fields such as customer credit limit, ICE, and supplier lead time.
- Sales supports orders, confirmation/cancellation workflow, invoices, invoice PDFs, payment recording, partial payments, and invoice voiding.
- Purchases supports purchase orders, submit/approve/cancel, goods receipts, and supplier-return backend workflows.
- Reporting includes dashboard/report APIs and Excel exports.
- The frontend has workspace navigation and pages for products, inventory, stock operations (transfers/counts), warehouses, contacts, sales, invoices/payments, purchases, supplier returns, reports, and the Document Center.
- Frontend settings currently cover basic language/region preferences; theme controls are not connected.

### Important incomplete areas

- Inventory transfer and stock-count pages are now present; end-to-end workflow validation and operational edge-case review remain outstanding.
- Supplier returns have backend workflows and an operator-facing frontend page; end-to-end workflow validation remains outstanding.
- Customer sales returns, customer refunds, and credit-note workflows are not present as complete Sales service workflows in the reviewed API surface.
- Finance is not yet a full accounting subsystem: invoices/payments do not equal a general ledger, double-entry accounting, bank reconciliation, or complete financial statements.
- CRM is currently closer to customer/supplier directories than a full lead and opportunity management system.
- The barcode field exists, but a complete camera/scanner workflow is not implemented.
- A Document Center foundation is now integrated: private company-scoped upload/list/download/archive, a React inbox, extraction-attempt/outbox records, a mock provider worker, and human field-review APIs. Production OCR/provider integration, malware scanning, supplier/product matching, and transaction creation remain unimplemented.
- AI is currently documented as a roadmap; a runnable AI microservice and production AI features are not present in this snapshot.
- SaaS commercial capabilities such as subscription plans, trials, billing, usage limits, and self-service organization onboarding need dedicated implementation and verification.
- Production readiness still requires end-to-end validation, data reconciliation, operational backup/restore evidence, security review, and deployment controls.

### Validation note

The Document Center integration is not yet fully validated. The latest observed frontend CI run failed on an unrelated unused variable in StockOperationsPage; that variable has since been removed, but a fresh green run for the updated head has not been confirmed. The microservices validation run was cancelled while subsequent integration commits were being made. Local Docker/browser validation is still required.

## 4. Product capability map

Use the following status labels when planning work:

- **Existing:** capability is represented in the reviewed repository.
- **Partial:** a backend/data foundation or basic screen exists, but the complete business workflow is missing.
- **Planned:** proposed work; do not present it as already implemented.

| Area | Current position | Professional target |
|---|---|---|
| Identity and access | Existing foundation | Company onboarding, invitations, MFA, password recovery, email verification, granular roles and audit |
| Catalog | Existing basic product/category workflows | Variants, units of measure, price lists, bundles/kits, import/export, barcode label printing |
| Inventory | Partial-to-existing core stock operations | Transfers with in-transit states, stock counts, bin locations, batches/lots, serials, expiry, reservations, valuation, traceability |
| Purchasing | Existing purchase order and receipt workflows | Supplier bills, three-way matching, returns, supplier credits, supplier performance |
| Sales | Existing orders, invoices and payments | Picking/packing/delivery, customer returns, refunds, credit notes, customer statements |
| CRM | Basic customer/supplier directory | Leads, pipeline, activities, tasks, follow-ups, interaction history, segments |
| Finance | Partial invoicing/payment capabilities | Double-entry ledger, accounts, expenses, bills, cash/bank, reconciliation, receivable/payable ageing and statements |
| Reporting | Existing event-based reports and exports | Profitability, COGS, stock valuation, cash flow, ageing, saved reports and scheduled reports |
| Document center | Partial foundation | Production OCR, supplier/product matching, reviewed draft transaction creation, retention and malware scanning |
| AI | Planned | Explainable stock/sales forecasts, suggested replenishment, grounded read-only assistant and anomaly review |
| SaaS operations | Partial technical tenant foundation | Self-service signup, plans, trial, billing, usage limits, tenant lifecycle and admin console |
| Integrations | Foundation needed | API keys, webhooks, accounting/e-commerce/shipping/payment integrations |
| Localization | Partial | Complete French/Arabic UI and RTL, Moroccan tax setup, legal document templates, MAD and configurable tax rules |

## 5. Document Center + Smart Document Scanner

**Recommendation: add this as a major product capability.** It can save customers substantial manual data entry and connect purchasing, inventory, and finance. It should be designed as a document workflow, not simply a camera button.

### 5.1 Separate two scanning experiences

Do not mix these two features:

1. **Document Scanner:** captures invoices, receipts, delivery notes, bank statements and purchase orders, then extracts business information.
2. **Product Barcode Scanner:** scans a product or location barcode/QR code to identify inventory items and accelerate receiving, picking, transfers, counts, and sales.

They may share camera permissions and mobile UI components, but they have different data models and business rules.

### 5.2 Document types and resulting workflows

| Document type | Initial use | Suggested result |
|---|---|---|
| Supplier invoice / vendor bill | Read supplier, invoice number, dates, tax, totals and line items | Draft supplier bill, matched to supplier and optionally to a purchase order |
| Expense receipt | Read merchant, date, currency, tax and total | Draft expense awaiting review and approval |
| Delivery note / goods received note | Read supplier, products, quantities and references | Proposed goods receipt matched to an approved purchase order |
| Customer purchase order | Read customer, requested products, quantities, prices and delivery dates | Draft sales order for confirmation |
| Customer invoice / credit note | Capture and archive a customer-issued document | Reviewed document linked to the customer and relevant transaction |
| Bank statement | Read statement rows, dates, references and amounts | Reconciliation suggestions; never silently post accounting entries |

Start with **supplier invoices, expense receipts, and delivery notes**. These have clear links to the existing purchasing, inventory, and future finance workflows.

### 5.3 Recommended user experience

1. User opens **Documents** on desktop or mobile.
2. User uploads a PDF/image or captures a multi-page document with the phone camera.
3. The app checks file type, size, page count, and access rights; it stores the original privately under the correct tenant.
4. Image preprocessing corrects rotation, perspective, contrast, and cropping where possible.
5. An asynchronous worker performs OCR and document classification, then extracts candidate fields and line items.
6. The user sees the original page next to the extracted data. Selecting a field should highlight its source area when the OCR provider supplies coordinates.
7. StockFlowAI suggests matching supplier/customer, product/SKU, purchase order, or existing transaction.
8. The user edits and confirms the draft. Low-confidence fields and mismatches must be clearly highlighted.
9. Only after an authorized user confirms the business action does StockFlowAI create a bill, expense, goods receipt, or sales order through the owning service.
10. The original document, extracted values, corrections, matching result, and approval history remain attached to the resulting record.

Suggested inbox states: **Uploaded → Processing → Needs review → Ready to create → Linked/Archived**, with **Failed/Unreadable** and a retry path.

### 5.4 Fields to extract

For supplier invoices, aim to identify:

- Supplier name and supplier identifiers (ICE, IF, professional tax identifier where present).
- Supplier invoice number and invoice date.
- Due date, currency, payment terms and payment reference/method.
- Product/service descriptions, SKU or supplier reference, quantity, unit, unit price.
- Discounts, tax rates, tax amounts, subtotal, total and amount due.
- Purchase order reference and delivery note reference.

For Moroccan documents, support French and Arabic layouts and mixed-language documents. Test local number/date formats, decimal separators, stamps, low-quality phone photos, multi-page scans and handwritten additions. Do not assume an OCR vendor supports every language or layout: evaluate providers with representative Moroccan documents before selecting one.

### 5.5 Reliability and safety rules

- OCR output is a **suggestion**, not an authoritative accounting record.
- Never auto-approve a bill, record a payment, post a journal entry, or alter stock merely because OCR returned values.
- Display field-level confidence and preserve the original document as evidence.
- Validate arithmetic: line totals, tax totals, discounts and grand total must reconcile; otherwise require review.
- Detect likely duplicate documents using tenant, supplier, document number, date, total and file checksum. Allow an authorized override with an audit reason.
- Match existing supplier/product/order records without creating duplicates automatically.
- Keep all extraction jobs, files and results tenant-isolated.
- Use private object storage, short-lived signed download links, encrypted transport/storage, file-size/page limits, malware scanning, access logs and retention/deletion rules.
- Treat document text as untrusted input. Never allow instructions embedded in a PDF to control an AI assistant or trigger actions.
- Keep provider credentials on the server. Do not send documents to an external OCR provider until privacy, retention, processing location, contractual terms and cost have been reviewed.
- Provide deletion/export policies and clear failure/retry behavior.

### 5.6 Technical architecture proposal

- **Document service:** metadata, upload authorization, tenant ownership, document status, links to business records and audit trail.
- **Private object storage:** original PDF/images and optionally normalized page images; never public file URLs.
- **Processing queue:** asynchronous OCR/classification jobs with retries, dead-letter handling and idempotency.
- **OCR provider adapter:** a replaceable interface so local or hosted OCR providers can be tested without coupling business logic to one vendor.
- **Extraction/normalization layer:** maps provider output into versioned StockFlowAI document schemas.
- **Review API/UI:** returns extracted fields, confidence, source coordinates, warnings and suggested matches.
- **Business integration:** approved draft creation goes through Sales, Purchases, Inventory or Finance APIs; the Document service must not write directly into another service database.
- **Observability:** processing duration, failure rate, provider cost per page, correction rate, duplicate rate and extraction accuracy.

### 5.7 Delivery stages

- **DOC-01 — Capture and archive:** document inbox, PDF/image upload, mobile camera capture, private storage, tenant security, status and audit.
- **DOC-02 — OCR proof of concept:** compare providers on a labeled set of real, permission-cleared Moroccan invoices and receipts; measure field and line-item accuracy, languages, cost and latency.
- **DOC-03 — Human review:** side-by-side preview, editable fields, confidence warnings, duplicate detection and supplier matching.
- **DOC-04 — Purchasing integration:** create reviewed draft supplier bills and proposed goods receipts matched to purchase orders.
- **DOC-05 — Expense and customer-order workflows:** draft expenses and sales orders.
- **DOC-06 — Bank statements and advanced matching:** reconciliation suggestions after finance ledger and bank-account models exist.

## 6. Other high-value ideas to make the product feel professional

### Inventory and warehouse operations
- Transfers should have draft, approved, in-transit, partially received, completed and cancelled states where the business flow requires them.
- Add storage bins/locations inside warehouses.
- Add batch/lot, serial number, expiry and warranty traceability where relevant.
- Add reservations and available-to-promise quantities, so the app distinguishes on-hand, reserved, available and incoming stock.
- Add inventory valuation and COGS using a deliberately selected costing method (for example, weighted average or FIFO); document and test it before showing profit margins.
- Add barcode label/QR generation for products, lots, serial numbers and locations.
- Add guided cycle counts and discrepancy approval.

### Sales, fulfilment and customer experience
- Customer returns, inspection/disposition, refunds and credit notes.
- Quotes/estimates that convert to sales orders.
- Picking lists, packing slips, delivery notes and shipment tracking.
- Customer statements and a secure customer portal for invoices, orders and payment status.
- Price lists, customer-specific pricing, discounts and approval limits.

### Purchasing and supplier experience
- RFQs and supplier quotations.
- Purchase approvals and budgets.
- Supplier bills matched against purchase orders and goods receipts (three-way match).
- Supplier return, supplier credit and payment tracking.
- Supplier lead-time and fulfillment performance.

### Finance and accounting
- Build a real double-entry ledger before claiming accounting completeness.
- Chart of accounts, journals, journal entries and period closing.
- Expenses, vendor bills, cash accounts, bank accounts and payment allocations.
- Bank statement import and reconciliation.
- Receivable/payable ageing, customer/supplier statements, P&L, balance sheet and cash-flow report.
- Product gross margin should be based on reliable costing and return data, not simply selling price minus the last purchase price.

### SaaS platform
- Self-service organization signup and guided setup wizard.
- Trial and subscription lifecycle, plans, invoices, payment provider integration and failed-payment handling.
- Seat, storage, document-scan and API usage limits with visible usage meters.
- Team invitations, role templates and optional approval policies.
- Platform admin console for tenant support without cross-tenant data leakage.
- Tenant export, retention and deletion workflows.
- Feature flags and plan-based entitlements enforced on the server, not only hidden in the frontend.

### Trust, automation and integrations
- In-app and email notifications for low stock, approvals, overdue invoices, receipts and failed document processing.
- A searchable audit trail of sensitive business changes.
- Public API documentation, API keys, webhooks, idempotency and integration logs.
- CSV/XLSX imports with column mapping, validation preview, error report and rollback-safe processing.
- Scheduled reports and saved filters.
- Data export and backup/restore processes that are tested, not just documented.

### AI that earns user trust
- Stockout and demand forecasts with data sufficiency indicators.
- Smart reorder recommendations showing stock on hand, reserved quantity, demand history, lead time, safety stock, suggested quantity and why.
- Sales forecast with actual-vs-predicted evaluation.
- Read-only business assistant with links to the records/reports supporting each answer.
- Anomaly review queue for unusual stock changes, pricing, returns or payment patterns.
- AI-generated explanations must identify the data window, model version and uncertainty. Business writes require existing permissions and explicit user approval.

## 7. Moroccan market readiness

Design a proper localization layer rather than hard-coding Moroccan rules into individual screens.

- Company legal identity and address.
- ICE, IF and professional tax identifier fields where applicable.
- Configurable VAT/TVA rates and exemption reasons, including effective dates and tax treatment per product/service.
- Invoice series and sequential numbering controls.
- French and Arabic invoice/document templates, including correct Arabic shaping and RTL layout.
- MAD as a default currency, with multi-currency support where needed.
- Local date, decimal and number formatting.
- Customer/supplier legal details and invoice payment references.
- Tax reports and export formats reviewed with a qualified Moroccan accounting/tax professional.

The Moroccan General Tax Code (CGI), Article 145, describes invoice information such as seller identity and tax identifiers, transaction date, buyer identity/address and ICE, goods/services, prices/quantities, VAT, and payment references/method. The implementation must be checked against the current official text and applicable exceptions before describing StockFlowAI invoices as legally compliant. This roadmap is not legal or tax advice.

## 8. Suggested priority and release sequence

Prioritize complete business workflows over cosmetic features.

### Foundation — close the current ERP gaps
1. Complete Inventory Transfers and Stock Counts frontend flows; verify lifecycle, permissions and idempotency.
2. Complete Supplier Returns frontend flow.
3. Design and implement Customer Returns, Refunds and Credit Notes across Sales, Inventory and Finance boundaries.
4. Complete Moroccan invoice data, tax configuration and invoice PDF review.
5. Improve pagination, filters, validation, empty states, import/export and browser end-to-end tests.

### Finance and SaaS — become a real business product
6. Design the Finance domain and double-entry accounting model before implementing reports that depend on it.
7. Add expenses, vendor bills, cash/bank, reconciliation, receivables/payables and financial statements.
8. Build company onboarding, team invitations, subscription plans, billing, entitlements and usage limits.
9. Add granular approvals, notifications and a platform support console.

### Document Intelligence — practical differentiator
10. Build Document Center upload/archive and mobile capture.
11. Run an OCR provider proof of concept on representative French/Arabic Moroccan documents.
12. Add human review, duplicate checks and supplier/PO matching.
13. Integrate reviewed supplier bills, expenses and goods receipts.

### Growth and intelligence
14. Add advanced CRM and customer/supplier portals.
15. Add barcode, batches, serials and expiry tracking based on target-segment needs.
16. Add AI forecasting and explainable replenishment.
17. Add read-only AI assistant and advanced insights after data quality and permissions are proven.
18. Add external integrations based on actual customer demand.

## 9. Definition of “professional”

A feature is not complete merely because it has a model, endpoint or screen. Each released workflow should include:

- Correct tenant isolation and server-side authorization.
- Validated input, business rules and clear API errors.
- Idempotency for retryable operations and safe transaction boundaries.
- Audit trail for sensitive state changes.
- Loading, empty, success, error and retry UI states.
- Pagination, filtering and responsive/mobile support where relevant.
- Automated unit/API/security tests plus end-to-end tests for the real user journey.
- Documentation, migration/rollback plan and operational monitoring.
- Verified behavior against real service contracts and non-destructive test data.

For data-bearing workflows, test failure and retry cases, not only the happy path. For external providers, test timeouts, duplicate callbacks, unavailable services, cost limits and data-retention behavior.

## 10. Product decisions to discuss before implementation

These are decisions for product discovery; no assumption is made here:

1. **Initial customer segment:** wholesalers/distributors, retail shops, or general SMEs?
2. **Document Scanner first use case:** supplier invoices, expense receipts, or delivery notes? Recommendation: begin with supplier invoices + delivery notes because they connect to existing purchasing and inventory flows.
3. **Accounting scope:** full accounting ledger or operational finance first, with accountant/export integrations?
4. **Subscription model:** free trial and tiered plans, or a simpler paid plan first?
5. **Mobile strategy:** responsive web/PWA with camera capture first, or a separate mobile app later?
6. **OCR provider:** decide only after testing sample documents for French, Arabic and mixed layouts, data privacy, deployment region, accuracy and per-page cost.

## 11. Success metrics

Track product outcomes, not only number of modules:

- Time to create a product, purchase order, sales order and invoice.
- Percentage of goods receipts matched to purchase orders.
- Stock-count variance and frequency of negative/incorrect stock incidents.
- Supplier invoice extraction accuracy by field and line item.
- Percentage of scanned documents accepted without correction.
- Duplicate-document detection precision.
- Time from upload to reviewed draft.
- Monthly active companies and active users per company.
- Trial-to-paid conversion, subscription retention and churn.
- API error rate, service availability, queue lag and failed background jobs.
- Forecast error and reorder recommendation acceptance rate.

## 12. Reference material

Official product documentation/pages reviewed on 2026-12-05:

- Zoho Inventory — product overview and capabilities: https://www.zoho.com/us/inventory/
- Zoho Inventory — multi-warehouse operations and transfers: https://www.zoho.com/us/inventory/help/warehouses/warehouse-operations.html
- Zoho Books — Documents inbox, autoscan and transaction creation: https://www.zoho.com/sa/books/help/documents/documents.html
- Odoo 20 — document digitization for vendor bills and refunds: https://www.odoo.com/documentation/20.0/applications/finance/accounting/vendor_bills/invoice_digitization.html
- Cin7 Core — Smart Reorder and evidence behind suggested replenishment: https://help.core.cin7.com/hc/en-us/articles/10955759303055-Smart-Reorder
- Google Cloud Document AI — processor list and supported processor fields/languages: https://docs.cloud.google.com/document-ai/docs/processors-list
- Morocco Ministry of Economy and Finance — Code Général des Impôts 2026: https://www.finances.gov.ma/Publication/dgi/2025/cgi-2026-fr.pdf

---

**Working principle:** Build a trustworthy Moroccan business operations platform first. Add document intelligence where it removes real manual work. Add AI only where the product has reliable data and can explain its recommendations.
