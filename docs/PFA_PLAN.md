# StockFlowAI — Decisions and plan to finish the PFA

> Written 2026-12-06 after a full review of the repository (branch `feat/retire-monolith`).
> This replaces the earlier planning documents (product vision, project study, execution backlog).
> Progress is tracked in `PROJECT_REFERENCE.md`, section 7.

## 1. Where the project stands

StockFlowAI is a multi-company ERP for small distributors: catalogue, multi-warehouse stock,
customers and suppliers, sales with invoices and payments, purchasing with receipts and returns,
documents, reports and an audit trail.

| Area | Verdict |
|---|---|
| Architecture: 9 Django services, one database each, nginx gateway, RabbitMQ with outbox, inbox and sagas | **Strong.** Above the usual PFA level. Keep it as is. |
| Security: token auth, per-company isolation, role permissions checked in every service, audit trail | **Strong.** |
| Business coverage | **Good, with 2 gaps a jury will notice:** sales invoices have no VAT, and there is no screen to manage users. |
| Frontend | **Good base, half finished:** 11 of 16 pages are still English-only although the app offers French and Arabic. |
| "AI" in the name | **Weak.** Document OCR (Tesseract) is coded but switched off (`mock` by default). There is no forecasting yet. |
| Tests | **Uneven:** documents 23, reporting 23, auth 18, but catalog 1, crm 1, inventory 2. No end-to-end test. |
| Docs | **Too many overlapping plans.** Cleaned up on 2026-12-06 (section 5). |

**Bottom line:** the architecture is done. What remains is to make the product **correct**
(VAT, users), **complete** (all pages translated), and to earn the **AI** in its name.

## 2. What comparable products do

- **Odoo** is the only one of the big open-source ERPs that lists demand forecasting and automatic
  replenishment (purchase proposals) as features. **ERPNext** has a strong stock core (multi-warehouse,
  stock ledger, valuation) but no built-in forecasting. **InvenTree** focuses on parts and manufacturing.
- Small-business tools (Zoho Inventory, inFlow, EazyStock, Netstock) sell "AI replenishment". In practice
  it means: forecast demand per product, compute a reorder point
  (*demand during the supplier lead time + safety stock*, safety stock ≈ 1.65 × σ(daily demand) × √lead time
  for a 95 % service level), and propose orders the user approves. They also warn that a guessed
  lead time gives a confident but wrong answer, so the lead time used must be shown.
- Open-source Django microservice demos (order/stock/payment sagas with an outbox) stop at
  e-commerce examples. **An ERP with these patterns and a forecasting service is a strong,
  uncommon PFA.**

**Decision:** StockFlowAI's AI is *explainable replenishment*: forecasts, days of stock left,
reorder points and draft purchase orders, each with its evidence and accuracy, approved by a person.
Plus document OCR that pre-fills supplier invoices. No generic chatbot.

## 3. Decisions

### Keep
All 9 services, `services/eventing`, `services/common`, the gateway with Swagger, the React frontend,
the audit trail, the demo seed (`scripts/demo`), `PROJECT_REFERENCE.md`, the architecture document
and the service READMEs.

### Remove (done 2026-12-06)
| Removed | Why |
|---|---|
| `docs/PRODUCT_VISION_AND_ROADMAP.md`, `docs/PROJECT_STUDY_AND_IMPLEMENTATION_PLAN.md`, `docs/EXECUTION_BACKLOG.md` | Three overlapping plans written before the migration; replaced by this file. Still in git history. |
| `docs/FRONTEND_API_MAP.md` | Hand-kept route list; the gateway's Swagger (`/api/docs/`) is generated and always right. |
| `docs/FRONTEND_INTEGRATION_TEST_PLAN.md` | Described the removed monolith fallback; replaced by the E2E test in phase 5. |
| `docs/DOCUMENT_INTELLIGENCE_EVALUATION.md` | Said no OCR was integrated; Tesseract is integrated. Phase 4 documents the real behaviour. |
| `docs/DEPLOYMENT_SECURITY.md` | Monolith-era runbook (six databases, one Django). A microservices version comes with phase 6 if deployment is in scope. |
| `.postman/`, `postman/` | Empty Postman workspace stubs. |

### Add now
A root `README.md` (the repository had none: it is the first thing a reviewer opens).

### Do not build (out of scope for the PFA)
Kubernetes, a separate accounting/finance service, multi-currency, online payments, a mobile app,
a generic chatbot, more microservices without a clear owner. They add risk, not marks.

## 4. Plan

Each phase ends with tests, an updated `PROJECT_REFERENCE.md` and a commit.

### Phase 1 — Business correctness *(small–medium)* — ✅ done 2026-12-06
1. **VAT on sales invoices.** Use each product's tax rate (20 % by default): lines show HT, VAT, TTC;
   invoice totals and payments use TTC; the PDF shows HT / VAT per rate / TTC and the company's ICE.
   Reporting and the dashboard follow. Re-run the demo seed.
2. **Users page** (ADMIN): list, invite/create, change role, deactivate. The API exists (`MANAGE_USERS`).
3. **Company settings page**: name, address, ICE, phone, e-mail used on invoices.

### Phase 2 — Finish the interface *(medium)* — ✅ done 2026-12-06
1. ✅ Translate the 11 remaining pages (Products, Inventory, Stock operations, Warehouses, Contacts, Sales,
   Invoices, Purchases, Supplier returns, Documents, Reports) in English, French and Arabic, with RTL.
2. ✅ Shared UI pieces (status badges, empty states, confirmation dialog, table pagination) so every page
   looks and behaves the same.

### Phase 3 — AI Service *(large, the core of the PFA)* — ✅ done 2026-12-06
New `ai-service` (Django, own database), fed by the existing business events (sales lines, stock movements,
receipts with real lead times). Read-only towards other services; it never changes stock or orders itself.
1. **Demand forecast** per product (company level): weekly exponential smoothing with a weekday profile and
   Croston-SBA, compared with a moving-average baseline; accuracy (WAPE on weekly totals; MAPE fails on days
   without sales) measured on the last 4 weeks and shown. *Added after phase 6:* a gradient-boosting
   machine-learning model (scikit-learn, trained on all products of the company) competes in the same
   backtest and is used for the products where it is the most accurate.
2. **Days of stock left** and **stock-out risk** per product.
3. **Reorder point and quantity** from demand, measured supplier lead time and a 95 % service level,
   with the numbers used shown ("based on 41 units/week, lead time 4 days measured on 6 receipts").
4. **Draft purchase orders** grouped by supplier: the user reviews, edits and confirms; the frontend
   then calls the Purchases API (so approval rules and the audit trail still apply).
5. **Frontend "AI" page** plus dashboard cards: at-risk products, suggested orders, forecast chart with
   history and confidence band.
6. Tests on known synthetic series; the 90-day demo data makes the demo realistic.

### Phase 4 — Document intelligence end to end *(medium)* — ✅ done 2026-12-06
1. Turn on the local Tesseract provider by default (runs in the container; no document leaves the machine).
2. One flow in the UI: upload a supplier invoice → OCR suggestions → review fields → supplier invoice draft →
   match with the purchase order and receipt → approve. Differences (price, quantity) highlighted.
3. Measure field accuracy on the demo PDFs and document it.

### Phase 5 — Robustness and quality *(medium)* — ✅ done 2026-12-06
1. ✅ Cache token introspection for 30–60 s (today every request of every service calls Auth).
2. ✅ Move the duplicated `authentication.py` / `permissions.py` into `services/common`.
3. ✅ Tests for catalog, CRM and inventory APIs; one Playwright end-to-end test
   (sign in → sales order → confirm → invoice → payment → dashboard); run both in CI.
4. ✅ Serializers on the remaining APIViews so Swagger shows every request body.

### Phase 6 — Optional, if time remains — ✅ done 2026-12-06
Alerts (low stock, overdue invoices, failed sagas) in the app and by e-mail; Prometheus and Grafana
dashboards; a microservices deployment guide.

## 5. Order and why

1 → 2 → 3 → 4 → 5, then 6 if time remains.
Phase 1 removes the errors a jury can spot in a minute (an invoice without VAT, no way to add an employee).
Phase 2 makes every screen consistent before the demo. Phase 3 is what makes this an *AI* ERP and
deserves the most time. Phases 4 and 5 strengthen the demo and the technical defence.

## Sources consulted
- Open-source inventory and ERP comparisons: <https://business.org/finance/inventory-management/best-open-source-software/>,
  <https://www.cleverence.com/articles/for-business/best-open-source-inventory-management-software-4827/>,
  <https://www.spotsaas.com/compare/erpnext-vs-odoo-inventory>
- Reorder point, safety stock and AI replenishment in small-business ERPs:
  <https://www.stok.ly/reorder-point-safety-stock-and-risk-scoring/>, <https://www.cin7.com/blog/ai-demand-planning/>,
  <https://www.guideflow.com/blog/replenishment-planning-software>
- Django saga/outbox reference projects: <https://github.com/grkn/Order_Payment_Stock_Saga_Pattern>,
  <https://github.com/anjakammer/RabbitMQ-with-Django>
