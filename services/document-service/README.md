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
- `POST /api/documents/{uuid}/process/` — queue a versioned extraction attempt (requires `MANAGE_DOCUMENTS`).
- `GET /api/documents/{uuid}/extractions/latest/` — inspect the latest extraction and proposed fields.
- `POST /api/documents/{uuid}/extractions/{extraction_uuid}/fields/{field_uuid}/review/` — accept, correct, or reject one proposed field.

Supported initial types: supplier invoice, expense receipt, delivery note, customer purchase order, customer invoice, credit note, bank statement, other.

## Permission setup

After the Auth Service database has been migrated, register the permission definitions:

```bash
docker compose --env-file .env -f infra/docker-compose.microservices.yml exec auth-service python manage.py sync_permission_codes
```

This command defines `VIEW_DOCUMENTS` and `MANAGE_DOCUMENTS`; it does not grant them automatically. Assign the required codes to the appropriate company roles through the reviewed role-permission administration process.

## Extraction and review boundary

The asynchronous extraction lifecycle, durable outbox/worker, provider contract, mock provider, local Tesseract OCR adapter, confidence/evidence fields, and human accept/correct/reject review API are implemented. The frontend can queue processing, poll status, and review proposed fields.

`DOCUMENT_EXTRACTION_PROVIDER` defaults to `mock`. Set it to `tesseract` to enable local OCR for PDF/PNG/JPEG documents. The image includes Tesseract language data for French, English, and Arabic; `DOCUMENT_OCR_LANGUAGES` and `DOCUMENT_OCR_MAX_PAGES` configure language selection and the PDF page cap. The Tesseract adapter extracts text and conservative suggestions for Moroccan ICE, invoice number/date, total amount, and currency. These are heuristic suggestions only: accuracy must be evaluated against representative real invoices, and every field requires human review. Unknown provider names fail explicitly rather than silently falling back.

Accepted/corrected invoice number, date, total, currency, and ICE can be reviewed in the frontend. A CRM supplier can be selected by ICE, then the frontend requests a Purchases supplier-invoice draft. Purchases verifies the source document through a shared-secret internal endpoint and accepts only a company-owned `SUPPLIER_INVOICE` in `VERIFIED` state. Duplicate supplier invoice numbers are rejected.

The current Purchases integration stores a draft invoice header only. Line-item/product matching, tax/VAT breakdown, due dates, supplier-bill approval/posting, payment, accounting entries, and stock movements are **not implemented**. OCR output never directly posts a transaction.

## Local development

Configure `DOCUMENTS_DB_PASSWORD`, `DOCUMENTS_DJANGO_SECRET_KEY`, and `DOCUMENT_EXTRACTION_PROVIDER=mock` (or `tesseract` to opt into OCR) in the ignored root `.env`, then start the stack:

```bash
docker compose --env-file .env -f infra/docker-compose.microservices.yml up -d --build documents-db documents-service api-gateway
docker compose --env-file .env -f infra/docker-compose.microservices.yml exec documents-service python manage.py check
```

The private document volume is named `documents-private-data`. Back it up and include it in retention/deletion operations. Do not expose the volume or `MEDIA_ROOT` through Nginx static file serving.
