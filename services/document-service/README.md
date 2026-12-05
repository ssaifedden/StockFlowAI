# StockFlowAI Document Service — DOC-01

The Document Service is the tenant-scoped private inbox for source business documents. It is independently deployed and owns only document metadata and private file storage. It never writes to Catalog, Purchases, Sales, Inventory, or Finance databases.

## Delivered in DOC-01

- Private PDF/JPEG/PNG upload with a 20 MB default limit.
- File signature validation (not just browser-supplied MIME type or extension).
- SHA-256 checksum and duplicate rejection within the same company.
- Company-scoped list/detail/download/archive APIs.
- Auth Service token introspection and dedicated VIEW_DOCUMENTS / MANAGE_DOCUMENTS permissions.
- Private Docker volume storage; no public media URL or unauthenticated file route.

## API

- `GET /api/documents/` — list the caller's company documents.
- `POST /api/documents/` — multipart upload: `file`, `document_type`, optional `notes`.
- `GET /api/documents/{uuid}/` — metadata.
- `GET /api/documents/{uuid}/download/` — authenticated attachment download.
- `POST /api/documents/{uuid}/archive/` — archive without deleting the original.

Supported initial types: supplier invoice, expense receipt, delivery note, customer purchase order, customer invoice, credit note, bank statement, other.

## Permission setup

After the Auth Service database has been migrated, register the permission definitions:

```bash
docker compose --env-file .env -f infra/docker-compose.microservices.yml exec auth-service python manage.py sync_permission_codes
```

This command defines `VIEW_DOCUMENTS` and `MANAGE_DOCUMENTS`; it does not grant them automatically. Assign the required codes to the appropriate company roles through the reviewed role-permission administration process.

## Important boundary

This is the capture-and-archive milestone only. OCR, AI extraction, confidence scores, field review, supplier/product matching, and conversion to bills or receipts are **not implemented**. Uploaded documents remain unprocessed until the OCR provider evaluation and asynchronous processing stages are approved. No business transaction is created from an upload.

## Local development

Configure `DOCUMENTS_DB_PASSWORD` and `DOCUMENTS_DJANGO_SECRET_KEY` in the ignored root `.env`, then start the stack:

```bash
docker compose --env-file .env -f infra/docker-compose.microservices.yml up -d --build documents-db documents-service api-gateway
docker compose --env-file .env -f infra/docker-compose.microservices.yml exec documents-service python manage.py check
```

The private document volume is named `documents-private-data`. Back it up and include it in retention/deletion operations. Do not expose the volume or `MEDIA_ROOT` through Nginx static file serving.
