# DOC-02B — Durable dispatch and extraction worker

## Runtime components

- `documents-service`: authenticated upload and extraction-request API.
- `documents-outbox`: polls the document database outbox and publishes committed events.
- `documents-worker`: consumes extraction requests and creates versioned review proposals.
- `rabbitmq`: durable broker already shared by the microservices stack.

## Delivery guarantees

1. API request, extraction version, document status, and outbox event are committed in one database transaction.
2. Dispatcher claims bounded batches using PostgreSQL row locks with `skip_locked`.
3. Messages are persistent, the queue is durable, and publisher confirms are enabled.
4. Outbox claims have a five-minute lease; abandoned claims become eligible for republishing.
5. Publish failures use exponential retry delay and become dead-letter records after eight attempts.
6. A crash after broker publish but before marking the outbox row published can cause redelivery. This is intentional at-least-once delivery.
7. Worker locks the extraction row and applies its result in one database transaction. If the worker crashes, the transaction rolls back; completed attempts are idempotently acknowledged on redelivery.

## Current processing behavior

The worker is wired to `MockExtractionProvider`. It proves the end-to-end event lifecycle and transitions a completed attempt to `NEEDS_REVIEW`, but it does not perform OCR and therefore returns no extracted fields. A local Tesseract provider (`DOCUMENT_EXTRACTION_PROVIDER=tesseract`) is also available; see `docs/PFA_PLAN.md`, phase 4.

## Deployment

Compose starts separate `documents-outbox` and `documents-worker` processes. Both use the documents database and RabbitMQ credentials from environment variables. The worker shares the private document volume with the API service so it can read the original uploaded file.

## Explicit non-goals

- No supplier invoice or purchase draft is created.
- No inventory or stock movement is written.
- No automatic verification or posting occurs.
- No OCR provider or cloud document service is selected.
