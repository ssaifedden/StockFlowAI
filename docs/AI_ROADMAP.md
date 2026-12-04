# StockFlowAI — AI Roadmap

> Status: **Planned / not implemented**. This document records the agreed AI product scope and delivery order. Technologies and model choices remain subject to a small proof of concept and evaluation against the project's real data.
> Last updated: 2026-12-03

## 1. Product vision

StockFlowAI's AI layer should turn ERP records into understandable forecasts, alerts, and decision support. It is not intended to be a generic chatbot or an autonomous operator.

The AI layer must:
- Use only data belonging to the authenticated company.
- Respect the user's existing roles and permissions.
- Explain the evidence behind recommendations and expose uncertainty.
- Keep people in control: AI may recommend or prepare an action, but a user must explicitly approve business mutations such as purchase orders, payments, stock adjustments, and invoice changes.
- Clearly distinguish observed facts, forecasts, and generated explanations.

## 2. Agreed feature scope

### 2.1 Core features — first delivery

| Priority | Feature | Expected capability | Main data dependencies |
|---|---|---|---|
| P0 | Stock demand and depletion forecasting | Estimate future demand, days until stockout, and risk by product/warehouse | Dated sales/order lines, stock movements, current balances, product activity |
| P0 | Smart replenishment recommendations | Suggest reorder timing and quantity using demand, available stock, safety stock, and supplier lead time where available | Forecasts, balances, minimum stock, purchase history, supplier/receipt lead times |
| P0 | Sales forecasting | Forecast sales quantity/revenue by period and optionally product/category | Historical sales, invoice/order status, dates, quantities, prices, returns/credits when supported |
| P1 | Company-aware AI Business Assistant | Answer natural-language questions using authorized ERP data and link answers to supporting reports/records | Authenticated user context, permission-filtered reports and domain services |
| P1 | Business insights | Summarize trends, risks, opportunities, and notable changes with evidence | Sales, inventory, purchases, CRM, and payment reports |

P0 is the initial predictive AI milestone. The assistant and narrative insights follow once safe, permission-filtered data access is available.

### 2.2 Advanced features — later iterations

| Priority | Feature | Expected capability | Main data dependencies |
|---|---|---|---|
| P2 | Anomaly detection | Flag unusual stock changes, sales movements, pricing changes, or operational patterns for review | Reliable event history and sufficient baseline data |
| P2 | Customer intelligence / churn risk | Identify declining engagement or customers whose purchase activity has materially changed | Customer-linked sales history and a defined churn label/window |
| P2 | Supplier intelligence | Compare supplier delivery reliability, price changes, and fulfillment performance | Purchase orders, receipts, returns, supplier history |
| P2 | Product profitability insights | Rank products by gross margin/contribution using reliable cost and sales data | Sales prices, purchase costs, returns, and any available cost adjustments |
| P3 | Document intelligence | Extract structured fields from supplier invoices, delivery notes, and product lists | Secure file upload, OCR/document parser, validation and review workflow |
| P3 | Financial insights | Explain receivables/payables trends and provide cash-flow scenarios | Complete payment, invoice, purchase, and due-date history |
| P3 | Natural-language report generation | Turn a user request into a permission-safe report/table/chart | Approved report/query catalogue and validated query execution |

These advanced features are candidates, not delivery commitments. Confirm feasibility, labels, data quality, and supervisor scope before implementation.

## 3. AI Center user experience

Proposed frontend navigation:

- **AI Overview** — company-level summary, top risks, opportunities, and model/data freshness.
- **Stock Intelligence** — demand forecasts, stockout risk, and replenishment suggestions.
- **Sales Forecast** — forecast charts, actual-vs-predicted comparison, and forecast horizon.
- **Business Assistant** — natural-language questions with cited supporting figures/records.
- **Insights & Alerts** — anomaly and business insight review queue.
- **Customer / Supplier Intelligence** — advanced analysis when data is sufficient.
- **Document Intelligence** — extraction review and approval.
- **AI Settings & Model Performance** — enabled features, model version, last training/evaluation, and quality metrics.

The interface must label mock/demo data clearly until endpoints are connected. Forecast charts must show the historical/forecast boundary and the forecast horizon.

## 4. Delivery sequence

The sequence below is dependency-aware. It can overlap with frontend work after the required API/data contracts are stable.

| Phase | Work | Exit criteria |
|---|---|---|
| AI-00 | Scope, data inventory, architecture and threat review | Approved feature definitions, data owners, tenant/security boundaries |
| AI-01 | Historical data readiness | Required dated records exist, statuses are defined, missing/duplicate data is profiled |
| AI-02 | Feature/data pipeline and baseline metrics | Reproducible company-scoped datasets, time-based train/validation/test split |
| AI-03 | Stock demand/depletion forecasting | Baseline beats or is compared honestly with naive baselines; error metrics documented |
| AI-04 | Replenishment recommendations | Explainable quantity/timing formula, constraints and user approval flow tested |
| AI-05 | Sales forecasting | Forecasts evaluated by horizon and segment; uncertainty displayed where possible |
| AI-06 | Business insights | Insights generated from trusted metrics, with evidence and deduplication |
| AI-07 | Business Assistant | Read-only, permission-filtered tools; grounded answers; prompt-injection and tenant-isolation tests |
| AI-08 | Frontend AI Center integration | Loading/error/empty states, charts, explanations, feedback and approval UX |
| AI-09 | Advanced AI capabilities | Add anomaly/customer/supplier/document/financial features only after data readiness |
| AI-10 | Evaluation, security and operational readiness | Quality report, audit trail, monitoring, rollback and failure behavior documented |

## 5. Data readiness requirements

Before training or forecasting, inspect the actual schemas and data quality. Do not assume that a table or field exists simply because a feature would benefit from it.

Minimum candidate history:
- Sales order and line dates, quantities, product/company identifiers, and lifecycle status.
- Invoice dates and payment status where revenue/cash collection is analyzed.
- Stock movement timestamps, movement type, quantity, warehouse, and product.
- Current stock balances and minimum-stock settings.
- Purchase order dates, line quantities, supplier identifiers, receipt dates, and received quantities.
- Returns, cancellations, and adjustments so demand and financial measures are not overstated.

Rules:
- Exclude drafts, cancelled transactions, and other non-effective records according to documented business definitions.
- Avoid data leakage: train only on information that would have been available at the forecast date.
- Use chronological validation/test splits, not random splits for time-series forecasts.
- Start with simple baselines (for example, recent-period averages/seasonal-naive forecasts) before complex models.
- Do not promise reliable predictions for products with insufficient history. Return an explicit "insufficient data" state.

## 6. Proposed technology direction

All choices below are **proposals**, not locked dependencies:

| Component | Candidate | Intended role |
|---|---|---|
| ERP core | Existing Django REST Framework | Authentication, permissions, tenant context, authoritative business operations |
| AI service | FastAPI | Separately deployable inference/analysis API |
| Data processing | Python, Pandas | Feature preparation and evaluation |
| Classical ML | Scikit-learn | Baselines, classification, anomaly detection where appropriate |
| Time-series models | Statsmodels or other evaluated library | Demand and sales forecasting |
| Local LLM runtime | Ollama | Optional local language-model serving for assistant experiments |
| LLM | A suitable locally runnable model (candidate family: Llama) | Natural-language explanation and tool orchestration, not authoritative arithmetic |
| UI | Existing React + TypeScript frontend | AI Center and visualizations |

Do not select a model solely by popularity. Run a proof of concept on the available hardware and representative data. Verify each model's license and redistribution terms before packaging or deployment. The local LLM is optional; predictive features must work independently of it.

## 7. Security, privacy and human approval

- Django remains the source of truth for identity, company membership, permissions, and business writes.
- AI requests must carry verified user/company context from the authenticated backend; never trust a company ID supplied by the browser or prompt.
- The AI service must not have unrestricted direct access to all tenant databases. Prefer narrowly scoped, permission-checked Django endpoints or an explicitly designed service boundary.
- Every data retrieval tool must enforce tenant filtering and permission checks server-side.
- Treat user prompts, uploaded documents, and retrieved text as untrusted input. Defend against prompt injection and data exfiltration.
- Do not expose secrets, credentials, internal prompts, other companies' data, or unauthorized personal/customer data.
- The assistant is read-only in the initial release. Any future action proposal must be validated by Django and require explicit user confirmation.
- Record AI requests/actions with appropriate metadata, model/version, tenant, user, and approval outcome. Avoid storing unnecessary sensitive prompt or document content.
- Apply file size/type limits, malware scanning where available, access controls, retention rules, and safe deletion for uploaded documents.
- Define timeouts, rate limits, resource limits, and graceful fallback when the model/service is unavailable.

## 8. Evaluation and acceptance criteria

| Capability | Candidate metrics / checks |
|---|---|
| Stock and sales forecasting | MAE, WAPE/MASE where suitable, bias, performance by forecast horizon and product segment |
| Replenishment | Stockout rate, excess-stock rate, service level, recommendation acceptance and override rate |
| Anomaly detection | Precision, recall, false-positive rate, human review outcomes |
| Customer risk | Precision/recall and calibration against a clearly defined churn label |
| Document extraction | Field-level exact match/accuracy and human correction rate |
| Assistant | Grounded-answer rate, factual accuracy, refusal behavior, permission tests, latency |
| Security | Cross-company isolation tests, permission tests, prompt-injection tests, audit verification |

Every model release should record dataset window, feature definitions, model/version, evaluation results, limitations, and rollback target. A confidence score must be calibrated or clearly described; do not display arbitrary percentages.

## 9. Cost approach

Target a low-cost development and PFA demo:
- Prefer open-source Python libraries and local inference for development.
- No paid LLM API is required for the initial proof of concept.
- Local inference still has hardware, electricity, and performance costs.
- Production hosting, domain, storage, monitoring, and optional hosted AI APIs may incur costs later.
- Check model licenses and third-party service terms before commercial use.

## 10. Initial PFA scope recommendation

To protect delivery time, the recommended demonstrable AI MVP is:
1. Stock demand/depletion forecast for products with sufficient history.
2. Explainable replenishment recommendation (suggestion only; user approves).
3. Sales forecast with actual-vs-predicted chart.
4. Read-only Business Assistant answering a small, approved set of company-scoped questions.

Treat anomaly detection, churn prediction, supplier scoring, document extraction, and financial forecasting as stretch goals unless the supervisor explicitly requires them and data/time permit.

## 11. Definition of done

An AI feature is not complete merely because a model returns output. It is complete only when it has:
- documented data definitions and eligibility/insufficient-data behavior;
- tenant and permission enforcement;
- baseline comparison and evaluation results;
- API contract and error/timeout behavior;
- UI states and explanation of limitations;
- tests, auditability, and operational notes;
- user approval for any consequential business action.

## 12. Current status

- AI roadmap and proposed scope: documented.
- Baseline stock demand endpoint: **implemented** at `GET /api/reports/ai/stock-demand/`. It uses confirmed sales-order quantities, active company products, active-warehouse stock balances, and a configurable calendar-day moving average. It returns explicit insufficient-history states and stock coverage estimates.
- Baseline sales revenue endpoint: **implemented** at `GET /api/reports/ai/sales-revenue/`. It uses issued, partially paid, and paid non-void invoices with a configurable calendar-day moving average.
- AI Insights frontend page: **implemented** at `/ai`, consuming both endpoints and displaying stock coverage/risk and revenue baseline results.
- These endpoints are transparent statistical baselines, **not trained machine-learning models**. They do not yet model seasonality, supplier lead times, safety stock, promotions, or uncertainty.
- Smart replenishment recommendations, model training/evaluation pipelines, a separately deployable FastAPI service, and the read-only Business Assistant: **not implemented yet**.
- Historical-data suitability and forecast quality: **not yet audited or evaluated**. Do not treat forecasts as production-grade until the chronological evaluation and security/reliability work in this roadmap is completed.
