# StockFlowAI

A multi-company ERP for small distributors, built as **event-driven microservices**:
catalogue, multi-warehouse stock, customers and suppliers, sales orders with invoices and payments,
purchasing with goods receipts and supplier returns, business documents with OCR, reports and a
full audit trail. Interface in English, French and Arabic (right-to-left).

> Final-year project (PFA). Status and roadmap: [`PROJECT_REFERENCE.md`](PROJECT_REFERENCE.md) ·
> plan to finish: [`docs/PFA_PLAN.md`](docs/PFA_PLAN.md).

| | |
|---|---|
| Student | *(to fill in)* |
| School / programme | *(to fill in)* |
| Supervisor | *(to fill in)* |
| Year | 2026–2027 |

## Architecture

```
React SPA (Vite) ──► nginx API gateway :8080 ──► 10 Django REST services, one PostgreSQL each
                                                     │
                                       RabbitMQ (stockflow.events): outbox → inbox, sagas
```

| Service | Owns |
|---|---|
| auth | companies, users, roles, permissions, token introspection |
| catalog | categories, products, prices, VAT rates |
| crm | customers, suppliers |
| inventory | warehouses, balances, movements, transfers, stock counts |
| sales | orders, invoices (PDF), payments, voids |
| purchases | purchase orders, receipts, supplier returns, supplier invoice drafts |
| documents | uploads, OCR extraction, human review |
| reporting | dashboard and Excel exports, built from events |
| audit | append-only trail of every change in every service |
| ai | demand forecasts, measured supplier lead times, reorder points and draft purchase orders a person approves |

Reliability patterns: transactional **outbox**, idempotent **inbox**, **sagas** for stock-changing
operations (sales confirmation, goods receipts, returns), idempotency keys on every mutation.
Details: [`docs/architecture/MICROSERVICES_ARCHITECTURE.md`](docs/architecture/MICROSERVICES_ARCHITECTURE.md).

## Run it locally

Requires Docker Desktop, Node.js 22+ and Python 3.11+ (for the demo seed).

```powershell
powershell -File scripts/prepare-microservices-env.ps1          # creates .env with random secrets
$env:COMPOSE_BAKE = "false"
docker compose --env-file .env -f infra/docker-compose.microservices.yml up -d --build --wait

# fictional demo company with 90 days of activity (see scripts/demo/README.md)
docker compose --env-file .env -f infra/docker-compose.microservices.yml exec -T auth-service python manage.py seed_demo_company > test-users-credentials.txt
python scripts/demo/seed_demo.py

cd frontend; npm ci; npm run dev                                  # http://localhost:5173
```

- API reference (Swagger, all services): <http://localhost:8080/api/docs/>
- RabbitMQ console: <http://127.0.0.1:15672>
- Demo sign-in: accounts and passwords are in `test-users-credentials.txt` (never committed).

## Quality

- Backend tests per service: `docker compose ... exec <name>-service python manage.py test`
- Frontend: `npm run format:check`, `npm run typecheck`, `npm test`, `npm run build`
- CI (GitHub Actions): every service is built, migrated, tested and probed through the gateway;
  the frontend is formatted, type-checked, tested and built.

## Repository layout

```
frontend/        React + TypeScript app
services/        the 10 services, plus eventing/ (outbox, inbox, sagas) and common/ (health, OpenAPI)
infra/           Docker Compose stack and the nginx gateway
scripts/         environment preparation and demo data
docs/            architecture, AI roadmap, PFA plan
```
