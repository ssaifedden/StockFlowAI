# DOC-02A — Extraction foundation

## Implemented in this slice

- Versioned extraction attempts linked to an immutable uploaded document.
- Explicit lifecycle states: queued, processing, needs review, verified, failed, rejected.
- Extracted values retain confidence, evidence text, page number, and review metadata.
- A transactional outbox row is committed atomically with a new extraction request.
- A provider-neutral Python protocol and deterministic mock adapter establish the OCR boundary.
- No OCR vendor, external API, credentials, or automatic business writes are configured.

## Safety and data ownership

Extraction output is a proposal, not an accounting or inventory fact. The document service does not create purchases, supplier invoices, stock receipts, or stock movements. A later human-review workflow must explicitly approve a proposed value before any downstream draft is created. Source files remain unchanged.

## Current operational limitation

This slice persists outbox events but does not yet publish them to RabbitMQ or execute OCR. A subsequent worker/dispatcher slice must implement claim leases, retry/backoff, dead-letter handling, idempotent processing, and observability before the pipeline is enabled in production.
