import { AxiosError, AxiosHeaders } from "axios";
import { describe, expect, it } from "vitest";
import { translate } from "../../lib/i18n";
import type { MessageKey, TranslateVars } from "../../lib/i18n";
import {
  buildDraftOrders,
  buildExplanation,
  buildForecastSeries,
  filterItems,
  isServiceUnavailable,
  leadTimeLabel,
  parseQuantity,
  topFeatures,
} from "./replenishment";
import type { ReplenishmentItem } from "./replenishment";

const t = (key: MessageKey, vars?: TranslateVars) => translate(key, vars, "en");

function item(overrides: Partial<ReplenishmentItem> = {}): ReplenishmentItem {
  return {
    product_id: 8,
    sku: "ZT-MON-027",
    product_name: "Monitor",
    unit: "unit",
    on_hand: 12,
    on_order: 0,
    minimum_stock: 9,
    avg_daily_demand: 0.85,
    weekly_demand: 5.95,
    days_of_stock: 14.1,
    lead_time_days: 10,
    lead_time_source: "MEASURED",
    lead_time_samples: 3,
    safety_stock: 4.2,
    reorder_point: 12.7,
    suggested_quantity: 18,
    risk: "HIGH",
    supplier_id: 2,
    supplier_name: "EuroTech",
    unit_cost: 2350,
    suggested_value: 42300,
    model: "seasonal_ses",
    wape: 0.42,
    reasons: ["BELOW_REORDER_POINT"],
    ...overrides,
  };
}

const baseOptions = { today: "2026-12-06", currency: "MAD", notes: "AI proposal", uniqueSuffix: "12345" };

describe("buildDraftOrders", () => {
  it("groups selected rows by supplier with the purchases API body shape", () => {
    const items = [
      item({ product_id: 1, supplier_id: 2, lead_time_days: 10 }),
      item({ product_id: 2, supplier_id: 2, lead_time_days: 21, unit_cost: null, suggested_quantity: 5 }),
      item({ product_id: 3, supplier_id: 7, supplier_name: "Atlas", lead_time_days: 3, suggested_quantity: 4 }),
      item({ product_id: 4, supplier_id: 7 }), // not selected
      item({ product_id: 5, supplier_id: null, supplier_name: null }), // no supplier
    ];
    const drafts = buildDraftOrders(items, {
      ...baseOptions,
      selected: new Set([1, 2, 3, 5]),
      quantities: { 1: "20" },
    });
    expect(drafts).toHaveLength(2);
    const [euro, atlas] = drafts;
    expect(euro.body).toEqual({
      supplier_id: 2,
      order_number: "BC-IA-20261206-12345-2",
      order_date: "2026-12-06",
      expected_delivery_date: "2026-12-27",
      currency: "MAD",
      discount: "0.00",
      notes: "AI proposal",
      items: [
        { product_id: 1, quantity: "20", unit_cost: "2350.00" },
        { product_id: 2, quantity: "5", unit_cost: "0.00" },
      ],
    });
    expect(euro.value).toBe(47000);
    expect(euro.productIds).toEqual([1, 2]);
    expect(atlas.supplierName).toBe("Atlas");
    expect(atlas.body.expected_delivery_date).toBe("2026-12-09");
  });

  it("skips lines whose quantity was cleared or set to zero", () => {
    const drafts = buildDraftOrders([item({ product_id: 1 }), item({ product_id: 2, supplier_id: 9 })], {
      ...baseOptions,
      selected: new Set([1, 2]),
      quantities: { 1: "0", 2: "" },
    });
    expect(drafts).toEqual([]);
  });
});

describe("parseQuantity", () => {
  it("falls back to the suggestion and rejects invalid input", () => {
    expect(parseQuantity(undefined, 18)).toBe(18);
    expect(parseQuantity("7", 18)).toBe(7);
    expect(parseQuantity("2,5", 18)).toBe(2.5);
    expect(parseQuantity("-3", 18)).toBe(0);
    expect(parseQuantity("abc", 18)).toBe(0);
  });
});

describe("explanations", () => {
  it("labels the lead-time source", () => {
    expect(leadTimeLabel(item(), t)).toBe("10 d · measured on 3 receipts");
    expect(leadTimeLabel(item({ lead_time_source: "SUPPLIER" }), t)).toBe("10 d · supplier setting");
    expect(leadTimeLabel(item({ lead_time_source: "DEFAULT" }), t)).toBe("10 d · assumed");
  });

  it("builds the sentence list from the numbers", () => {
    const lines = buildExplanation(item(), t, { historyDays: 90, reviewDays: 14 });
    expect(lines[0]).toContain("Sells about 6 unit per week (0.85 per day on average)");
    expect(lines[1]).toBe("Lead time 10 days (measured on 3 receipts).");
    expect(lines[2]).toBe("Reorder point 12.7 = demand during the lead time 8.5 + safety stock 4.2.");
    expect(lines[3]).toContain("On hand 12 + on order 0 = 12");
    expect(lines[4]).toContain("Suggest ordering 18 unit");
    expect(lines[5]).toContain("42%");
  });

  it("handles products without demand or measured accuracy", () => {
    const lines = buildExplanation(
      item({ risk: "NO_DEMAND", avg_daily_demand: 0, days_of_stock: null, suggested_quantity: 0, wape: null }),
      t,
      { historyDays: 90, reviewDays: 14 },
    );
    expect(lines[0]).toBe("No sales in the last 90 days, so no demand is forecast.");
    expect(lines[4]).toBe("No order needed now.");
    expect(lines[5]).toContain("not enough history");
  });
});

describe("filters and chart series", () => {
  it("filters by order need and risk", () => {
    const items = [item({ product_id: 1 }), item({ product_id: 2, risk: "LOW", suggested_quantity: 0 })];
    expect(filterItems(items, "all")).toHaveLength(2);
    expect(filterItems(items, "toOrder").map((i) => i.product_id)).toEqual([1]);
    expect(filterItems(items, "high").map((i) => i.product_id)).toEqual([1]);
  });

  it("merges history and forecast in date order", () => {
    const series = buildForecastSeries(
      [{ date: "2026-12-05", quantity: 2 }],
      [{ date: "2026-12-06", quantity: 0.9, lower: 0, upper: 2.3 }],
    );
    expect(series).toEqual([
      { date: "2026-12-05", history: 2 },
      { date: "2026-12-06", forecast: 0.9, band: [0, 2.3] },
    ]);
  });
});

describe("isServiceUnavailable", () => {
  const withStatus = (status?: number) =>
    new AxiosError(
      "x",
      "ERR",
      undefined,
      undefined,
      status === undefined
        ? undefined
        : { status, statusText: "", data: null, headers: {}, config: { headers: new AxiosHeaders() } },
    );
  it("treats missing service as unavailable, not other errors", () => {
    expect(isServiceUnavailable(withStatus(503))).toBe(true);
    expect(isServiceUnavailable(withStatus(404))).toBe(true);
    expect(isServiceUnavailable(withStatus())).toBe(true);
    expect(isServiceUnavailable(withStatus(403))).toBe(false);
    expect(isServiceUnavailable(new Error("boom"))).toBe(false);
  });
});

describe("topFeatures", () => {
  it("lists the most used features of the machine-learning model, largest first", () => {
    const info = {
      name: "gradient_boosting",
      available: true,
      trained_products: 25,
      training_samples: 4243,
      feature_importance: { mean_7d: 0.1, std_28d: 0.41, mean_14d: 0.15, days_since_sale: 0.14 },
    };
    expect(topFeatures(info)).toEqual(["std_28d", "mean_14d", "days_since_sale"]);
    expect(topFeatures({ ...info, available: false })).toEqual([]);
    expect(topFeatures(undefined)).toEqual([]);
  });
});
