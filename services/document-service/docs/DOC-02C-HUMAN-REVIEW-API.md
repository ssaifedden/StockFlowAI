# DOC-02C — Human review API

## Read endpoint

`GET /api/documents/{document_id}/extractions/latest/`

Returns the latest company-scoped extraction attempt, its lifecycle state, provider metadata, raw text, and proposed fields. Requires `VIEW_DOCUMENTS`.

## Review endpoint

`POST /api/documents/{document_id}/extractions/{extraction_id}/fields/{field_id}/review/`

Requires `MANAGE_DOCUMENTS`. Supported decisions:

- `ACCEPTED`: retain the extracted value as reviewed.
- `CORRECTED`: requires an explicit `reviewed_value`.
- `REJECTED`: reject the proposed field.

Each decision records the reviewer ID and timestamp. A field can only be reviewed once while pending. Company scoping is enforced through the source document relationship.

When every field has been reviewed, the extraction becomes `VERIFIED` if all fields were accepted or corrected, or `REJECTED` if any field was rejected. Only a fully verified extraction advances the document status to `VERIFIED`. Archived documents cannot be reviewed.

## Safety boundary

Review endpoints only update extraction and document review metadata. They do not create supplier invoices, purchase drafts, goods receipts, payments, or stock movements. Downstream business creation remains a separate, explicit workflow requiring its own validation and user confirmation.

## Current limitation

The mock extraction adapter returns no fields. The review API is implemented and tested with seeded proposal fields; the UI and real OCR provider remain subsequent slices.
