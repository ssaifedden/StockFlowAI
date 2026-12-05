# Document Intelligence Evaluation — DOC-02

**Status:** Evaluation specification; no OCR provider selected or integrated yet.  
**Scope:** Supplier invoices and supporting documents captured by DOC-01.  
**Decision rule:** Do not send company documents to an external processor until security, privacy, legal, and cost review is approved.

## 1. DOC-02 objective

Introduce asynchronous document understanding without coupling OCR to purchasing or inventory writes. The pipeline must extract candidate values, preserve evidence and confidence, and route uncertain results to a human reviewer. An uploaded file must never create or post a purchase, supplier bill, stock receipt, or accounting entry by itself.

Initial languages are Arabic and French, including mixed-language documents. English may occur in supplier names or product descriptions.

## 2. Provider evaluation: mandatory gates

Evaluate self-hosted and managed OCR/document-AI candidates against the same anonymized or synthetic benchmark. Record provider, model/version, region, evaluation date, configuration, and per-document results.

| Area | Questions / acceptance evidence |
|---|---|
| Privacy and data use | Is customer content used for model training? Can training be contractually disabled? What are retention, deletion, subprocessors, and incident terms? |
| Residency and transfer | Where are files and extracted data processed and stored? Are cross-border transfers involved? Can region be pinned? |
| Security | Encryption in transit/at rest, tenant isolation, access controls, audit logs, key management, private networking, and documented certifications. |
| Arabic and French | Printed Arabic, French, mixed RTL/LTR text, Arabic-Indic and Western digits, diacritics, and transliteration of company names. |
| Moroccan fields | ICE, IF, RC, CNSS where applicable, VAT/TVA rates, MAD amounts, invoice number/date, supplier identity, and address. |
| Tables and totals | Line-item row/column association, SKU/designation, unit, quantity, unit price, discount, tax rate/amount, subtotal, and total. |
| Scan robustness | Multi-page PDFs, rotation, skew, low resolution, stamps, folds, shadows, compression, and photographed receipts. |
| Structured output | Stable JSON/schema output, page/region evidence, confidence per field, bounding boxes, and explicit missing/ambiguous values. |
| Operations | Throughput, latency, concurrency, retries, idempotency, availability, rate limits, observability, and version stability. |
| Economics | Price per page/document, minimum commitments, storage/egress, self-hosting infrastructure, and estimated cost at expected volume. |
| Portability | Exportability of raw OCR text, normalized fields, evidence, and annotations; ability to switch provider without losing review history. |

**Hard rejection gates:** undocumented training use; unacceptable retention/deletion terms; inability to establish tenant-safe processing; no acceptable processing region; or inability to prevent automatic business posting.

## 3. Benchmark dataset and protocol

Build a permissioned, de-identified benchmark before selecting a provider. Include supplier invoices and receipts representative of Moroccan SMEs.

Recommended initial set:
- At least 100 documents for a first comparative pass, expanding toward 300+ before production selection.
- Printed French, printed Arabic, mixed Arabic/French, and documents containing Arabic-Indic digits.
- Native PDFs and scanned/photo PDFs; single- and multi-page documents.
- Clear, rotated, skewed, low-resolution, stamped, and partially obscured examples.
- Tables with multiple lines, discounts, multiple VAT rates, and totals.
- Synthetic edge cases for missing ICE/IF, ambiguous dates, decimal separators, and inconsistent totals.

Two reviewers independently annotate ground truth; resolve disagreements and retain a versioned dataset manifest. Do not place real customer documents in public benchmark repositories or unapproved vendor sandboxes.

## 4. Field-level quality metrics

Report exact-match and normalized-match accuracy per field, plus precision/recall/F1 for line-item extraction. Never report only a single aggregate OCR score.

Required fields:
- Supplier legal/display name and identifiers (ICE, IF, RC when present).
- Invoice/receipt number, issue date, due date, and currency.
- Each line's description, quantity, unit, unit price, discount, tax rate, and line total.
- HT subtotal, VAT/TVA by rate, stamp/fees where present, and TTC total.
- Page number and source region for every extracted value.

Measure:
- Character error rate and word error rate for Arabic and French separately.
- Field exact-match and normalized accuracy.
- Line-item row completeness and column association accuracy.
- Numeric consistency: line extensions, subtotal, VAT, and grand-total reconciliation.
- Calibration: whether stated confidence corresponds to observed correctness.
- Human correction rate and median review time.

Provider selection must document results by language, document type, scan quality, and field. Define thresholds only after inspecting the benchmark distribution; do not invent a universal confidence threshold in advance.

## 5. Proposed asynchronous processing lifecycle

Keep document capture independent from extraction. Suggested lifecycle:

`UPLOADED → QUEUED → PROCESSING → NEEDS_REVIEW → VERIFIED`

Terminal/exception states:
- `FAILED_RETRYABLE` — transient provider/network failure; bounded retry with backoff.
- `FAILED_FINAL` — unsupported/corrupt file or exhausted retry policy.
- `REJECTED` — reviewer rejects the extraction or document classification.
- `ARCHIVED` — lifecycle/archive action; preserve audit history per retention policy.

Processing requirements:
1. Enqueue by document UUID after the upload transaction commits.
2. Use an outbox or equivalent reliable dispatch pattern; do not rely on an in-process fire-and-forget task.
3. Make jobs idempotent using document UUID, file checksum, pipeline version, and attempt/version key.
4. Store provider/model/version, processing timestamps, errors, raw text, normalized candidate JSON, and per-field confidence/evidence.
5. Keep original file immutable; reprocessing creates a new extraction version.
6. Apply bounded retries, dead-letter handling, timeouts, rate limits, and operator-visible health metrics.
7. Enforce company scope and permissions on every read, review, reprocess, and download endpoint.
8. Do not log document contents, secrets, or unnecessary personal data.

## 6. Human review and business boundary

The review UI should show the original page beside editable candidate fields, with source-page/region evidence and confidence indicators. Reviewers must be able to correct values, mark fields absent, reject the extraction, and record a reason.

After verification, DOC-02 may create a **Purchase Draft** only through an explicit user action and a separate authorized command. It must:
- Re-check supplier, currency, tax, and product mappings.
- Show unresolved matches and calculation differences.
- Use an idempotency key to prevent duplicate drafts.
- Preserve links to the source document and extraction version.
- Never confirm/post the purchase or create stock movements automatically.

## 7. Suggested implementation slices

- **DOC-02A — Provider-neutral contracts:** extraction schema, versioning, status model, audit events, and provider adapter interface.
- **DOC-02B — Queue and worker:** durable dispatch, idempotency, retry/dead-letter policy, and operational metrics; initially use a deterministic mock adapter.
- **DOC-02C — Benchmark harness:** dataset manifest, annotations, scoring script, and provider comparison report.
- **DOC-02D — Human review:** field correction workflow and verified extraction record.
- **DOC-02E — Approved provider adapter:** integrate only after documented approval of privacy, residency, security, quality, and cost.
- **DOC-02F — Purchase Draft handoff:** explicit reviewed conversion, permission checks, reconciliation, and idempotency.

## 8. Decision record template

Before enabling a real provider, record:
- Candidate and exact model/API version:
- Hosting/processing region:
- Training/data-use terms:
- Retention and deletion terms:
- Security review and unresolved risks:
- Benchmark dataset version and sample count:
- Arabic/French and field-level results:
- Latency and failure/retry results:
- Cost estimate at expected monthly volume:
- Human-review rate:
- Approved by / date:
- Rollback and provider-switch plan:

**Current decision:** no external OCR provider is approved by this document. DOC-02 implementation should begin with provider-neutral contracts, a mock adapter, durable asynchronous processing, and review workflow.
