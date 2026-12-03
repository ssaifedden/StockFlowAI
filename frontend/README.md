# StockFlowAI Frontend

React + TypeScript frontend for the StockFlowAI multi-company business management platform.

## Stack

- React 19 + TypeScript
- Vite
- Tailwind CSS
- React Router
- TanStack Query
- Axios
- Lucide icons
- Recharts

## Requirements

- Node.js 20.19+ or 22.12+
- npm 10+

## Setup

```bash
cd frontend
npm install
copy .env.example .env
npm run dev
```

On PowerShell, `copy` is supported. On macOS/Linux, use `cp .env.example .env`.

The Vite development server runs at http://localhost:5173.

## API configuration

Set `VITE_API_BASE_URL` in `.env`. For local development, keep `VITE_API_BASE_URL=/api`; Vite proxies those requests to Django at `http://127.0.0.1:8000`. Use a full API origin only when the frontend is deployed separately from the API and the backend CORS allowlist is configured.

## Authentication

The frontend uses the existing Django REST Framework token endpoints:

- `POST /api/auth/login/` with `{ "email", "password" }`
- `GET /api/auth/protected/` to validate a stored session on startup
- `POST /api/auth/logout/` to revoke the active token

The API client sends `Authorization: Token <token>` (not `Bearer`). The current backend does not expose refresh tokens, so the frontend does not attempt token refresh. Session credentials are stored in browser `localStorage` to match the existing token-auth contract; this is a pragmatic integration step, not the ideal long-term browser security model. Avoid deploying this over plain HTTP. A future backend migration to secure HttpOnly cookies would reduce token exposure to JavaScript.

For local development, Vite proxies `/api` requests to `http://127.0.0.1:8000`, avoiding a separate CORS requirement. Start Django on port 8000, then start Vite on port 5173. Do not set the frontend API base URL to `http://127.0.0.1:8000/api` for the normal Vite setup; use `/api` so the browser talks to the Vite origin and the proxy forwards the request. For a separately hosted frontend, configure the full API origin and the backend CORS allowlist.

The dashboard's business metrics and activity feed still use clearly labelled preview data; domain API integration is a separate follow-up task.

## Quality checks

```bash
npm run typecheck
npm run build
```
