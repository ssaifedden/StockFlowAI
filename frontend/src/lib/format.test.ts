import { describe, expect, it } from "vitest";
import { formatDateTime, formatMoney, formatSignedDifference, localDateValue } from "./format";

describe("format helpers", () => {
  it("uses the local calendar date, not UTC", () => {
    expect(localDateValue(new Date(2026, 0, 5, 23, 59))).toBe("2026-01-05");
  });

  it("treats invalid amounts as zero", () => {
    expect(formatMoney("not-a-number")).toBe(formatMoney(0));
  });

  it("formats money with the currency", () => {
    expect(formatMoney("12.5", "MAD")).toMatch(/12[.,]50/);
  });

  it("keeps unparseable dates and dashes empty ones", () => {
    expect(formatDateTime(null)).toBe("—");
    expect(formatDateTime("yesterday")).toBe("yesterday");
  });

  it("formats signed differences", () => {
    expect(formatSignedDifference("1293.00", "1290.00")).toMatch(/^\+3[.,]00$/);
    expect(formatSignedDifference("11.000", "12.000", 0, 3)).toBe("-1");
    expect(formatSignedDifference(undefined, "1")).toBeNull();
  });
});
