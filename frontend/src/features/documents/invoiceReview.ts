/** Pure helpers for reviewing OCR-extracted supplier invoice fields (no React, easy to test). */

export type ReviewDecision = "ACCEPTED" | "CORRECTED" | "REJECTED";

export interface ExtractedField {
  id: string;
  field_key: string;
  value: unknown;
  confidence: string | null;
  evidence: string;
  review_status: string;
  reviewed_value: unknown;
}

export interface InvoiceLineItem {
  sku: string;
  description: string;
  quantity: string;
  unit_price: string;
  line_total: string;
}

/** Line sent to POST /purchases/supplier-invoice-drafts/from-document/. */
export interface DraftLine {
  sku: string;
  description: string;
  quantity: string;
  unit_price: string;
}

/** Amounts closer than this are considered equal (one centime). */
export const AMOUNT_TOLERANCE = 0.01;
/** Below this OCR confidence a field is highlighted for a closer look. */
export const LOW_CONFIDENCE = 0.7;

export function findField(fields: readonly ExtractedField[], key: string): ExtractedField | undefined {
  return fields.find((field) => field.field_key === key);
}

/** The value a person approved: reviewed value if CORRECTED, extracted value if ACCEPTED, otherwise nothing. */
export function resolveReviewedValue(field: ExtractedField | undefined): unknown {
  if (!field) return undefined;
  if (field.review_status === "CORRECTED") return field.reviewed_value;
  if (field.review_status === "ACCEPTED") return field.value;
  return undefined;
}

/** Best current value for display hints: like resolveReviewedValue, but a PENDING field shows its extracted value. */
export function currentFieldValue(field: ExtractedField | undefined): unknown {
  if (!field || field.review_status === "REJECTED") return undefined;
  if (field.review_status === "PENDING") return field.value;
  return resolveReviewedValue(field);
}

/** A reviewed scalar as trimmed text, or undefined when rejected, pending, absent or blank. */
export function reviewedText(fields: readonly ExtractedField[], key: string): string | undefined {
  const value = resolveReviewedValue(findField(fields, key));
  if (value === undefined || value === null || typeof value === "object") return undefined;
  const text = String(value).trim();
  return text ? text : undefined;
}

/** Parses "1 290,50", "1290.50" or numbers; returns null when not a finite number. */
export function parseAmount(value: unknown): number | null {
  if (typeof value === "number") return Number.isFinite(value) ? value : null;
  if (typeof value !== "string") return null;
  const cleaned = value.replace(/[\s  ]/g, "").replace(",", ".");
  if (!cleaned || !/^[-+]?\d*\.?\d+$/.test(cleaned)) return null;
  const amount = Number(cleaned);
  return Number.isFinite(amount) ? amount : null;
}

function text(value: unknown): string {
  return value === undefined || value === null ? "" : String(value);
}

/** Tolerant reader for a line_items value (array of objects); anything else gives an empty list. */
export function parseLineItems(value: unknown): InvoiceLineItem[] {
  if (!Array.isArray(value)) return [];
  return value
    .filter((item): item is Record<string, unknown> => typeof item === "object" && item !== null)
    .map((item) => ({
      sku: text(item.sku),
      description: text(item.description),
      quantity: text(item.quantity),
      unit_price: text(item.unit_price),
      line_total: text(item.line_total),
    }));
}

/** quantity × unit price with 2 decimals, or "" when either is not a number. */
export function computeLineTotal(quantity: string, unitPrice: string): string {
  const qty = parseAmount(quantity);
  const price = parseAmount(unitPrice);
  if (qty === null || price === null) return "";
  return (Math.round(qty * price * 100) / 100).toFixed(2);
}

/** Updates one cell; editing quantity or unit price recomputes the line total. */
export function updateLineItem(
  items: readonly InvoiceLineItem[],
  index: number,
  key: keyof InvoiceLineItem,
  value: string,
): InvoiceLineItem[] {
  return items.map((item, position) => {
    if (position !== index) return item;
    const next = { ...item, [key]: value };
    if (key === "quantity" || key === "unit_price") {
      const total = computeLineTotal(next.quantity, next.unit_price);
      if (total) next.line_total = total;
    }
    return next;
  });
}

/** Lines for the invoice draft, from the accepted/corrected line_items only. Unusable rows are skipped. */
export function buildDraftLines(fields: readonly ExtractedField[]): DraftLine[] {
  return parseLineItems(resolveReviewedValue(findField(fields, "line_items")))
    .map((item) => ({
      sku: item.sku.trim(),
      description: item.description.trim(),
      quantity: normalizeDecimal(item.quantity, 3),
      unit_price: normalizeDecimal(item.unit_price, 2),
    }))
    .filter(
      (line): line is DraftLine =>
        line.quantity !== null && Number(line.quantity) > 0 && line.unit_price !== null && Number(line.unit_price) >= 0,
    );
}

function normalizeDecimal(value: string, digits: number): string | null {
  const amount = parseAmount(value);
  return amount === null ? null : amount.toFixed(digits);
}

export interface AmountCheck {
  actual: number;
  expected: number;
  difference: number;
  ok: boolean;
}

export interface InvoiceConsistency {
  /** Sum of line totals vs total excl. VAT. */
  linesVsHt: AmountCheck | null;
  /** Total excl. VAT + VAT vs total incl. VAT. */
  htPlusTaxVsTotal: AmountCheck | null;
}

function compare(actual: number, expected: number): AmountCheck {
  const difference = Math.round((actual - expected) * 100) / 100;
  return { actual, expected, difference, ok: Math.abs(actual - expected) <= AMOUNT_TOLERANCE + 1e-9 };
}

export function sumLineTotals(items: readonly InvoiceLineItem[]): number | null {
  if (items.length === 0) return null;
  let sum = 0;
  for (const item of items) {
    const total = parseAmount(item.line_total);
    if (total === null) return null;
    sum += total;
  }
  return Math.round(sum * 100) / 100;
}

export function checkConsistency(input: {
  lineItems: readonly InvoiceLineItem[];
  totalHt: unknown;
  totalTax: unknown;
  totalAmount: unknown;
}): InvoiceConsistency {
  const linesSum = sumLineTotals(input.lineItems);
  const ht = parseAmount(input.totalHt);
  const tax = parseAmount(input.totalTax);
  const ttc = parseAmount(input.totalAmount);
  return {
    linesVsHt: linesSum !== null && ht !== null ? compare(linesSum, ht) : null,
    htPlusTaxVsTotal:
      ht !== null && tax !== null && ttc !== null ? compare(Math.round((ht + tax) * 100) / 100, ttc) : null,
  };
}

/** Confidence "0.87" → 87 (percent) and whether it is low; null when unknown. */
export function confidenceInfo(
  confidence: string | number | null | undefined,
): { percent: number; low: boolean } | null {
  const value = parseAmount(typeof confidence === "number" ? confidence : (confidence ?? ""));
  if (value === null) return null;
  const ratio = value > 1 ? value / 100 : value;
  return { percent: Math.round(ratio * 100), low: ratio < LOW_CONFIDENCE };
}
