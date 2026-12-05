# StockFlowAI — Proposed AI Architecture

> Status: **Design proposal only**. No AI microservice or model is implemented by this document.
> Last updated: 2026-12-03

## 1. Architectural decision

Keep Django REST Framework as the authoritative ERP boundary. Introduce a separately deployable FastAPI AI service only when data contracts and security boundaries are ready.

The AI service is an analysis/inference component. It must not become a second source of truth for products, stock, orders, invoices, payments, users, or permissions.

## 2. Logical request flow

1. React sends an authenticated request to Django.
2. Django authenticates the user and resolves company context and permissions.
3. Django exposes only the permitted, company-scoped data needed for the requested AI task, or issues a short-lived service-scoped request to the AI service.
4. FastAPI validates the request contract and invokes a forecasting/model pipeline or a language model.
5. The AI service returns a structured result: answer/recommendation, evidence references, time window, model/version, limitations, and confidence/uncertainty where valid.
6. Django revalidates authorization and returns the result to React.
7. If the user wants to act on a recommendation, React submits a normal business command to Django; Django validates it and requires the appropriate permission and explicit confirmation.

Avoid giving the LLM unrestricted SQL/database access or allowing it to call arbitrary write endpoints.

## 3. Service responsibilities

### Django ERP API
- Identity, company context, RBAC and tenant isolation.
- Authoritative business calculations and records.
- Approved read-only analytics/data endpoints.
- Validation and execution of user-approved business actions.
- Audit events and user-visible permissions.

### FastAPI AI service
- Forecasting and inference orchestration.
- Feature transformation that is versioned and reproducible.
- Model loading/version selection and health endpoints.
- Structured results and model metadata.
- No independent user/tenant authorization; it must rely on trusted, authenticated service context and scoped data contracts.

### Model categories
- Forecasting: evaluate statistical/time-series and ML baselines against chronological holdouts.
- Anomaly detection: begin with transparent rules/statistical baselines before complex unsupervised models.
- Assistant: optional local LLM runtime (Ollama candidate) for natural-language interaction and explanations. Use approved tools with strict schemas; calculations and access control remain deterministic code.
- Document intelligence: add OCR/parsing only with secure upload, validation, and human review.

## 4. Multi-company data boundary

The existing ERP uses multiple PostgreSQL database aliases and scalar cross-database IDs. The AI service must not assume cross-database foreign keys or join all tenant data indiscriminately.

Preferred initial pattern:
- Django performs permission-checked, company-scoped queries in the owning database.
- Django sends a minimal, purpose-specific data payload to FastAPI.
- The payload includes trusted company scope and a request/correlation ID, but no client-controlled authority.
- FastAPI does not persist raw tenant datasets by default.
- Logs exclude secrets and unnecessary sensitive fields.

If a later design requires service-to-service access, use a dedicated service identity, private network, authenticated requests, narrow scopes, rotation, and explicit tenant-aware authorization tests.

## 5. Structured result contract (illustrative)

A response should be versioned and machine-readable. Example shape:

```json
{
  "schema_version": "1.0",
  "task": "stock_replenishment",
  "company_scope": "server_verified_context",
  "generated_at": "ISO-8601 timestamp",
  "model": {
    "name": "baseline-forecast",
    "version": "0.1.0"
  },
  "result": {
    "product_id": 123,
    "warehouse_id": 7,
    "forecast_horizon_days": 14,
    "recommended_quantity": 50,
    "reason_codes": ["LOW_COVERAGE", "LEAD_TIME_DEMAND"]
  },
  "evidence": [],
  "uncertainty": null,
  "limitations": ["Illustrative example only; not a production API contract."]
}
```

This is a design illustration, not an existing endpoint or committed schema. Do not expose the illustrative company_scope value as a real authorization mechanism.

## 6. Reliability and operations

- Set request timeouts, payload limits, rate limits, and concurrency limits.
- Use asynchronous/background jobs for training and long-running batch forecasts; keep interactive inference bounded.
- Version datasets, features, model artifacts, and response schemas.
- Monitor latency, failures, data freshness, model drift, and forecast error.
- Provide deterministic fallback or an explicit unavailable/insufficient-data response.
- Never silently fall back to fabricated/mock predictions.
- Support model rollback and disable switches per feature.
- Separate development/demo models from production models.

## 7. Security tests required

- Company A cannot retrieve or infer Company B data through any AI endpoint or assistant tool.
- A user without a report/domain permission cannot use the assistant to bypass it.
- Prompt injection in user text or uploaded documents cannot expand tools or reveal secrets.
- LLM output cannot directly execute SQL, shell commands, or business writes.
- Recommendations cannot create purchase orders, stock adjustments, invoices, or payments without a separate authorized, user-confirmed Django request.
- Audit events identify the user, company, feature, model/version, and approval outcome without logging unnecessary sensitive content.

## 8. Open decisions before implementation

- Which data fields and lifecycle statuses are reliable enough for each forecast?
- How much historical data exists per company/product?
- Which forecast horizon and aggregation (daily/weekly/monthly) are required?
- Which models outperform simple baselines on held-out chronological data?
- Can the target local LLM run acceptably on the available deployment hardware?
- What model licenses permit the intended PFA demo and any future commercial deployment?
- Which AI features are mandatory for the supervisor's scope?

Do not freeze model names, model sizes, or API contracts until these questions are tested.
