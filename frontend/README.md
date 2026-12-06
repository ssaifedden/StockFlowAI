# StockFlowAI Frontend

React + TypeScript single-page app for the StockFlowAI multi-company ERP. It talks only to the **API gateway**, never to a service directly.

## Stack

React 19, TypeScript, Vite, Tailwind CSS, React Router, TanStack Query, Axios, Lucide icons. Vitest + Testing Library for tests, Prettier for formatting.

## Setup

Requires Node.js 22.12+ and the microservices stack running (see the root `PROJECT_REFERENCE.md`, section 3).

```bash
cd frontend
npm ci
copy .env.example .env      # cp on macOS/Linux
npm run dev                 # http://localhost:5173
```

Keep `VITE_API_BASE_URL=/api`. Vite proxies `/api` to the gateway at `http://127.0.0.1:8080` (override with `VITE_API_PROXY_TARGET`). Use a full API origin only for a separately hosted frontend with CORS configured.

## Structure

```
src/
  App.tsx                 layout, menu and routes (one `navigation` list drives both)
  components/             shared UI: RequirePermission, ConfirmDialog (useConfirm), StatusBadge, EmptyState
  features/<domain>/      one folder per business area: pages + domain types
    audit/  auth/  catalog/  crm/  dashboard/  documents/  help/
    inventory/  purchases/  reports/  sales/  settings/  users/
  lib/
    api.ts                Axios instance: token header, 401 → sign-out event
    erpApi.ts             typed wrappers for every gateway endpoint
    queryKeys.ts          TanStack Query cache keys
    errors.ts             apiErrorMessage(): one readable message for any API error
    format.ts             money, number, local-date and date-time formatting
    i18n.tsx              t(key, vars), language switcher (EN / FR / AR with RTL)
  locales/                en.ts (source), fr.ts, ar.ts — typed, same keys
    pages/                one module per page (<page>En/Fr/Ar objects, keys prefixed by the page), spread into en/fr/ar
  test/setup.ts           Vitest setup
```

## Authentication and permissions

- `POST /api/auth/login/` returns a token; the client sends `Authorization: Token <token>`.
- On login and on startup `GET /api/auth/me/` loads the user's `roles` and `permissions`.
- `useAuth().can("VIEW_STOCK")` hides menu entries and quick actions the user cannot use, and `RequirePermission` shows a clear "no access" screen on direct URLs. This is **UX only**: every service enforces permissions again.
- Tokens are kept in `localStorage` because the backend issues DRF tokens. Serve the app over HTTPS only; HttpOnly cookies are a future hardening step.

## Pages

| Route | Page | Permission |
|---|---|---|
| `/` | Dashboard (Reporting service) | `VIEW_REPORTS` for figures |
| `/products` | Products & categories | `VIEW_PRODUCTS` |
| `/inventory`, `/stock-operations`, `/warehouses` | Stock | `VIEW_STOCK` |
| `/customers`, `/suppliers` | CRM | `VIEW_CUSTOMERS`, `VIEW_SUPPLIERS` |
| `/sales`, `/payments` | Sales orders, invoices & payments | `VIEW_SALES`, `VIEW_INVOICES` |
| `/purchases`, `/supplier-returns` | Procurement | `VIEW_PURCHASES` |
| `/documents` | Document inbox, OCR review | `VIEW_DOCUMENTS` |
| `/reports` | Reports and Excel exports | `VIEW_REPORTS` |
| `/audit` | Audit trail (Audit service) | `VIEW_AUDIT_LOGS` |
| `/users` | Users and roles (Auth service) | `MANAGE_USERS` |
| `/settings` | Language, company profile (editable with `MANAGE_COMPANY`) | — |

## Quality checks

```bash
npm run format:check   # Prettier (npm run format to fix)
npm run typecheck
npm test               # Vitest
npm run build
```

All four run in `.github/workflows/frontend.yml`.
