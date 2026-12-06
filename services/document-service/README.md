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

Docker Compose runs the local **Tesseract** provider (`DOCUMENT_EXTRACTION_PROVIDER=tesseract`; `mock` is the default only outside Compose, e.g. unit tests). No document leaves the machine. The image includes Tesseract data for French, English and Arabic; `DOCUMENT_OCR_LANGUAGES` and `DOCUMENT_OCR_MAX_PAGES` configure languages and the PDF page cap. Unknown provider names fail explicitly rather than silently falling back.

### Supplier invoice fields

`documents/extraction_providers.py` turns the OCR text into suggestions, each with evidence (the matched text), page and the page's OCR confidence:

| Key | Example | Notes |
|---|---|---|
| `supplier_ice` | `001224560000038` | First 15-digit ICE that is **not the buyer's own** (read from Auth by the worker) |
| `invoice_number`, `invoice_date` | `F26-48213`, `02/12/2026` | |
| `order_reference` | `BC-2026-0021` | "Votre commande", "Bon de commande", "Purchase order"… |
| `total_ht`, `total_tax`, `total_amount` | `41230.00`, `8246.00`, `49476.00` | Amounts must carry cents; `total_amount` prefers TTC / "net à payer" over HT |
| `currency` | `MAD` | DH/DHS → MAD |
| `line_items` | `[{sku, description, quantity, unit_price, line_total}]` | Lines shaped `SKU  description  xQTY  price = total` |

Before matching, `clean_ocr_text` repairs the spacing mistakes OCR makes inside codes and amounts (`BC- 2026`, `1450. 00`, `Totai`). Scanned images are converted to greyscale, upscaled to about 300 dpi and de-speckled.

### Measured accuracy

`python manage.py evaluate_invoice_ocr --count 30 --scan` generates invoices with a known answer (3 fonts, 3 number formats, buyer ICE before or after the supplier's, 1–4 lines) and compares every field exactly. Result on 2026-12-06 (Tesseract 5, 30 invoices):

| Field | Digital PDF | Simulated scan (150 dpi, ±1.2° skew, blur, noise) |
|---|---|---|
| supplier_ice | 100 % | 97 % |
| invoice_number | 100 % | 100 % |
| invoice_date | 100 % | 97 % |
| order_reference | 100 % | 87 % |
| total_ht | 100 % | 100 % |
| total_tax | 100 % | 97 % |
| total_amount | 100 % | 100 % |
| line_items (SKU, quantity and prices of every line) | 100 % | 70 % |
| **Overall** | **100 %** | **93 %** |

These are generated invoices in one layout family; real supplier invoices vary more, which is why every field stays a suggestion that a person accepts, corrects or rejects.

### From invoice to three-way match

After review, `POST /api/purchases/supplier-invoice-drafts/from-document/` with `order_reference` and the reviewed `lines` creates the draft, links the supplier's approved order with that number and matches lines to order lines by SKU. The Purchases match view then compares ordered, received and invoiced quantities, prices and VAT; approval is blocked while any variance remains.

Accepted/corrected invoice number, date, total, currency, and ICE can be reviewed in the frontend. A CRM supplier can be selected by ICE, then the frontend requests a Purchases supplier-invoice draft. Purchases verifies the source document through a shared-secret internal endpoint and accepts only a company-owned `SUPPLIER_INVOICE` in `VERIFIED` state. Duplicate supplier invoice numbers are rejected.

The current Purchases integration stores a draft invoice header only. Line-item/product matching, tax/VAT breakdown, due dates, supplier-bill approval/posting, payment, accounting entries, and stock movements are **not implemented**. OCR output never directly posts a transaction.

## Local development

Configure `DOCUMENTS_DB_PASSWORD`, `DOCUMENTS_DJANGO_SECRET_KEY`, and `DOCUMENT_EXTRACTION_PROVIDER=tesseract` (or `mock` without OCR) in the ignored root `.env`, then start the stack:

```bash
docker compose --env-file .env -f infra/docker-compose.microservices.yml up -d --build documents-db documents-service api-gateway
docker compose --env-file .env -f infra/docker-compose.microservices.yml exec documents-service python manage.py check
```

The private document volume is named `documents-private-data`. Back it up and include it in retention/deletion operations. Do not expose the volume or `MEDIA_ROOT` through Nginx static file serving.
