import { describe, expect, it } from "vitest";
import {
  buildDraftLines,
  checkConsistency,
  computeLineTotal,
  confidenceInfo,
  currentFieldValue,
  parseAmount,
  parseLineItems,
  resolveReviewedValue,
  reviewedText,
  updateLineItem,
} from "./invoiceReview";
import type { ExtractedField, InvoiceLineItem } from "./invoiceReview";

function field(overrides: Partial<ExtractedField> = {}): ExtractedField {
  return {
    id: "f1",
    field_key: "order_reference",
    value: "BC-2026-0021",
    confidence: "0.91",
    evidence: "Commande BC-2026-0021",
    review_status: "PENDING",
    reviewed_value: null,
    ...overrides,
  };
}

const lines: InvoiceLineItem[] = [
  { sku: "LAP-01", description: "Laptop", quantity: "12.000", unit_price: "1290.00", line_total: "15480.00" },
  { sku: "MOU-02", description: "Mouse", quantity: "10.000", unit_price: "75.00", line_total: "750.00" },
];

describe("resolveReviewedValue", () => {
  it("uses the extracted value when accepted", () => {
    expect(resolveReviewedValue(field({ review_status: "ACCEPTED" }))).toBe("BC-2026-0021");
  });

  it("uses the reviewed value when corrected", () => {
    expect(resolveReviewedValue(field({ review_status: "CORRECTED", reviewed_value: "BC-2026-0022" }))).toBe(
      "BC-2026-0022",
    );
  });

  it("ignores rejected, pending and missing fields", () => {
    expect(resolveReviewedValue(field({ review_status: "REJECTED" }))).toBeUndefined();
    expect(resolveReviewedValue(field())).toBeUndefined();
    expect(resolveReviewedValue(undefined)).toBeUndefined();
  });

  it("shows pending values as hints but never rejected ones", () => {
    expect(currentFieldValue(field())).toBe("BC-2026-0021");
    expect(currentFieldValue(field({ review_status: "REJECTED" }))).toBeUndefined();
  });

  it("reads reviewed text and drops blanks", () => {
    expect(reviewedText([field({ review_status: "CORRECTED", reviewed_value: "  BC-9 " })], "order_reference")).toBe(
      "BC-9",
    );
    expect(reviewedText([field({ review_status: "CORRECTED", reviewed_value: " " })], "order_reference")).toBe(
      undefined,
    );
    expect(reviewedText([], "order_reference")).toBeUndefined();
  });
});

describe("buildDraftLines", () => {
  const lineField = (overrides: Partial<ExtractedField>) =>
    field({ id: "l", field_key: "line_items", value: lines, ...overrides });

  it("sends accepted line items without line totals", () => {
    expect(buildDraftLines([lineField({ review_status: "ACCEPTED" })])).toEqual([
      { sku: "LAP-01", description: "Laptop", quantity: "12.000", unit_price: "1290.00" },
      { sku: "MOU-02", description: "Mouse", quantity: "10.000", unit_price: "75.00" },
    ]);
  });

  it("sends the corrected array when corrected and normalizes decimals", () => {
    const corrected = [
      { sku: " LAP-01 ", description: "Laptop", quantity: "11", unit_price: "1290,5", line_total: "" },
    ];
    expect(buildDraftLines([lineField({ review_status: "CORRECTED", reviewed_value: corrected })])).toEqual([
      { sku: "LAP-01", description: "Laptop", quantity: "11.000", unit_price: "1290.50" },
    ]);
  });

  it("sends nothing when rejected, pending or absent", () => {
    expect(buildDraftLines([lineField({ review_status: "REJECTED" })])).toEqual([]);
    expect(buildDraftLines([lineField({ review_status: "PENDING" })])).toEqual([]);
    expect(buildDraftLines([])).toEqual([]);
  });

  it("skips rows without a usable quantity or price", () => {
    const corrected = [
      { sku: "A", description: "", quantity: "0", unit_price: "5.00", line_total: "0" },
      { sku: "B", description: "", quantity: "abc", unit_price: "5.00", line_total: "" },
      { sku: "C", description: "", quantity: "2", unit_price: "", line_total: "" },
      { sku: "D", description: "", quantity: "2", unit_price: "5", line_total: "10" },
    ];
    expect(buildDraftLines([lineField({ review_status: "CORRECTED", reviewed_value: corrected })])).toEqual([
      { sku: "D", description: "", quantity: "2.000", unit_price: "5.00" },
    ]);
  });
});

describe("line item editing", () => {
  it("parses only arrays of objects", () => {
    expect(parseLineItems("nope")).toEqual([]);
    expect(parseLineItems([null, { sku: "X", quantity: 2 }])).toEqual([
      { sku: "X", description: "", quantity: "2", unit_price: "", line_total: "" },
    ]);
  });

  it("recomputes the line total when quantity or price changes", () => {
    const edited = updateLineItem(lines, 0, "quantity", "11");
    expect(edited[0].line_total).toBe("14190.00");
    expect(edited[1]).toBe(lines[1]);
    expect(updateLineItem(lines, 1, "description", "Wireless mouse")[1].line_total).toBe("750.00");
    expect(computeLineTotal("x", "1")).toBe("");
  });
});

describe("checkConsistency", () => {
  it("is ok when lines equal total HT and HT + VAT equals total", () => {
    const result = checkConsistency({
      lineItems: lines,
      totalHt: "16230.00",
      totalTax: "3246.00",
      totalAmount: "19476.00",
    });
    expect(result.linesVsHt).toMatchObject({ actual: 16230, expected: 16230, ok: true });
    expect(result.htPlusTaxVsTotal).toMatchObject({ ok: true, difference: 0 });
  });

  it("tolerates one centime and flags larger differences", () => {
    expect(
      checkConsistency({ lineItems: lines, totalHt: "16230.01", totalTax: null, totalAmount: null }).linesVsHt?.ok,
    ).toBe(true);
    const result = checkConsistency({ lineItems: lines, totalHt: "16000.00", totalTax: "3246", totalAmount: "19476" });
    expect(result.linesVsHt).toMatchObject({ ok: false, difference: 230 });
    expect(result.htPlusTaxVsTotal).toMatchObject({ ok: false, difference: -230 });
  });

  it("skips checks when a value is missing", () => {
    const result = checkConsistency({ lineItems: [], totalHt: undefined, totalTax: "1", totalAmount: "2" });
    expect(result).toEqual({ linesVsHt: null, htPlusTaxVsTotal: null });
  });
});

describe("small parsers", () => {
  it("parses amounts with spaces and commas", () => {
    expect(parseAmount("1 290,50")).toBe(1290.5);
    expect(parseAmount("41230.00")).toBe(41230);
    expect(parseAmount("")).toBeNull();
    expect(parseAmount("12abc")).toBeNull();
  });

  it("turns confidence into a percentage and flags low values", () => {
    expect(confidenceInfo("0.87")).toEqual({ percent: 87, low: false });
    expect(confidenceInfo("0.5")).toEqual({ percent: 50, low: true });
    expect(confidenceInfo(null)).toBeNull();
  });
});
