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

Set `VITE_API_BASE_URL` in `.env`. The default points to the local Django API at `http://127.0.0.1:8000/api`.

The dashboard currently uses clearly labelled preview data. Authentication and live API queries will be added after the API contract and token lifecycle are wired into the frontend.

## Quality checks

```bash
npm run typecheck
npm run build
```
