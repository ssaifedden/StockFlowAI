import { describe, expect, it } from "vitest";
import { translate } from "../../lib/i18n";
import type { Language, MessageKey, TranslateVars } from "../../lib/i18n";
import {
  alertKey,
  alertMessage,
  alertServicesFor,
  buildAlertNames,
  countBySeverity,
  mergeAlerts,
  pruneDismissed,
  readDismissed,
  relativeAge,
  safeAlertLink,
  writeDismissed,
} from "./alerts";
import type { Alert, AlertService, ApiAlert, AlertsResponse } from "./types";

function response(service: AlertService, alerts: ApiAlert[]): AlertsResponse {
  return { service, generated_at: "2026-12-06T09:00:00Z", count: alerts.length, alerts };
}

function apiAlert(id: string, severity: ApiAlert["severity"], since: string | null, type = "LOW_STOCK"): ApiAlert {
  return { id, type, severity, since, link: "/inventory", data: {} };
}

function asAlert(service: AlertService, alert: ApiAlert): Alert {
  return { ...alert, service, key: alertKey(service, alert.id) };
}

const tIn = (language: Language) => (key: MessageKey, vars?: TranslateVars) => translate(key, vars, language);
const t = tIn("en");
const names = buildAlertNames([{ id: 7, name: "Olive oil 1L", sku: "OIL-1" }], [{ id: 3, name: "Atlas Trading" }]);

describe("alertServicesFor", () => {
  it("maps each permission to its service", () => {
    expect(alertServicesFor(() => true)).toEqual(["inventory", "sales", "purchases"]);
    expect(alertServicesFor(() => false)).toEqual([]);
    expect(alertServicesFor((p) => p === "VIEW_STOCK")).toEqual(["inventory"]);
    expect(alertServicesFor((p) => p === "VIEW_INVOICES")).toEqual(["sales"]);
    expect(alertServicesFor((p) => p === "VIEW_PURCHASES" || p === "VIEW_INVOICES")).toEqual(["sales", "purchases"]);
  });

  it("does not open sales alerts for VIEW_SALES alone", () => {
    expect(alertServicesFor((p) => p === "VIEW_SALES" || p === "MANAGE_SALES")).toEqual([]);
  });
});

describe("mergeAlerts", () => {
  it("sorts HIGH, MEDIUM, LOW and the oldest first inside a severity", () => {
    const merged = mergeAlerts({
      inventory: response("inventory", [
        apiAlert("low-new", "MEDIUM", "2026-12-01"),
        apiAlert("out", "HIGH", "2026-11-20T08:00:00Z"),
        apiAlert("low-none", "MEDIUM", null),
      ]),
      sales: response("sales", [
        apiAlert("overdue", "HIGH", "2026-10-30"),
        apiAlert("old-med", "MEDIUM", "2026-11-02"),
      ]),
      purchases: response("purchases", [apiAlert("review", "LOW", "2026-09-01")]),
    });
    expect(merged.map((a) => a.key)).toEqual([
      "sales:overdue",
      "inventory:out",
      "sales:old-med",
      "inventory:low-new",
      "inventory:low-none",
      "purchases:review",
    ]);
  });

  it("keeps services that loaded when another did not", () => {
    const merged = mergeAlerts({ inventory: undefined, sales: response("sales", [apiAlert("x", "LOW", null)]) });
    expect(merged).toHaveLength(1);
    expect(merged[0].service).toBe("sales");
  });

  it("keeps equal ids from different services apart", () => {
    const merged = mergeAlerts({
      sales: response("sales", [apiAlert("failed-saga-1", "HIGH", null)]),
      purchases: response("purchases", [apiAlert("failed-saga-1", "HIGH", null)]),
    });
    expect(new Set(merged.map((a) => a.key)).size).toBe(2);
  });

  it("counts by severity", () => {
    const alerts = [apiAlert("a", "HIGH", null), apiAlert("b", "LOW", null), apiAlert("c", "HIGH", null)].map((a) =>
      asAlert("sales", a),
    );
    expect(countBySeverity(alerts)).toEqual({ HIGH: 2, MEDIUM: 0, LOW: 1 });
  });
});

describe("alertMessage", () => {
  const stock = { balance_id: 1, product_id: 7, warehouse_id: 2, warehouse_name: "Casablanca", minimum_stock: "10" };
  const saga = {
    saga_id: 9,
    saga_type: "SALES_ORDER_CONFIRMATION",
    aggregate_type: "SalesOrder",
    aggregate_id: 12,
    attempts: 4,
    last_error: "inventory timeout",
  };

  it("OUT_OF_STOCK names the product with its SKU", () => {
    const message = alertMessage({ type: "OUT_OF_STOCK", data: { ...stock, quantity: "0" } }, t, names);
    expect(message).toBe("Olive oil 1L (OIL-1) is out of stock in Casablanca (0 left, minimum 10).");
  });

  it("LOW_STOCK falls back to #id for an unknown product", () => {
    const message = alertMessage({ type: "LOW_STOCK", data: { ...stock, product_id: 99, quantity: "3" } }, t, names);
    expect(message).toBe("#99 is running low in Casablanca: 3 left, minimum 10.");
  });

  it("OVERDUE_INVOICE shows number, customer, days and amount", () => {
    const message = alertMessage(
      {
        type: "OVERDUE_INVOICE",
        data: {
          invoice_id: 42,
          invoice_number: "FAC-2026-0042",
          customer_name: "Hotel Atlas",
          due_date: "2026-10-30",
          days_overdue: 37,
          outstanding: "12000.00",
          currency: "MAD",
        },
      },
      t,
      names,
    );
    expect(message).toMatch(
      /^Invoice FAC-2026-0042 for Hotel Atlas is 37 days overdue, .*12,000.* still to collect\.$/,
    );
    expect(alertMessage({ type: "OVERDUE_INVOICE", data: { invoice_id: 1, days_overdue: 1 } }, t, names)).toContain(
      "is 1 day overdue",
    );
  });

  it("FAILED_SAGA and STUCK_SAGA describe the process", () => {
    expect(alertMessage({ type: "FAILED_SAGA", data: saga }, t, names)).toBe(
      "The automatic process SALES_ORDER_CONFIRMATION for SalesOrder #12 failed (attempts: 4).",
    );
    expect(alertMessage({ type: "STUCK_SAGA", data: { ...saga, status: "RETRY" } }, t, names)).toBe(
      "The automatic process SALES_ORDER_CONFIRMATION for SalesOrder #12 is stuck in RETRY (attempts: 4).",
    );
  });

  it("SUPPLIER_INVOICE_TO_REVIEW names the supplier", () => {
    const data = { draft_id: 5, invoice_number: "SUP-88", supplier_id: 3, total: "500", currency: "MAD", age_days: 9 };
    expect(alertMessage({ type: "SUPPLIER_INVOICE_TO_REVIEW", data }, t, names)).toMatch(
      /^Supplier invoice SUP-88 from Atlas Trading \(.*500.*\) has been waiting 9 days for review\.$/,
    );
    const unknown = { ...data, invoice_number: null, supplier_id: 4, total: null };
    expect(alertMessage({ type: "SUPPLIER_INVOICE_TO_REVIEW", data: unknown }, t, names)).toBe(
      "Supplier invoice #5 from #4 (amount unknown) has been waiting 9 days for review.",
    );
  });

  it("translates and never leaves a placeholder", () => {
    const samples: Pick<Alert, "type" | "data">[] = [
      { type: "OUT_OF_STOCK", data: { ...stock, quantity: "0" } },
      { type: "LOW_STOCK", data: { ...stock, quantity: "2" } },
      {
        type: "OVERDUE_INVOICE",
        data: { invoice_number: "F-1", customer_name: "X", days_overdue: 3, outstanding: "1" },
      },
      { type: "FAILED_SAGA", data: saga },
      { type: "STUCK_SAGA", data: { ...saga, status: "PENDING" } },
      { type: "SUPPLIER_INVOICE_TO_REVIEW", data: { draft_id: 1, supplier_id: 3, total: "1", age_days: 2 } },
      { type: "SOMETHING_NEW", data: {} },
    ];
    for (const language of ["en", "fr", "ar"] as const) {
      for (const sample of samples) {
        const message = alertMessage(sample, tIn(language), names);
        expect(message, `${language} ${sample.type}`).not.toMatch(/\{\w+\}/);
        expect(message.length).toBeGreaterThan(5);
      }
    }
    expect(alertMessage(samples[0], tIn("fr"), names)).toContain("rupture de stock");
    expect(alertMessage(samples[0], tIn("ar"), names)).toContain("نفد مخزون");
    expect(alertMessage(samples[6], t, names)).toBe("New alert: SOMETHING_NEW.");
  });
});

describe("dismissed ids", () => {
  it("stores ids per user", () => {
    writeDismissed(1, ["sales:a", "sales:a", "inventory:b"]);
    writeDismissed(2, ["sales:c"]);
    expect(readDismissed(1)).toEqual(["sales:a", "inventory:b"]);
    expect(readDismissed(2)).toEqual(["sales:c"]);
    writeDismissed(1, []);
    expect(readDismissed(1)).toEqual([]);
  });

  it("ignores broken storage values", () => {
    localStorage.setItem("stockflow-dismissed-alerts:5", "{not json");
    expect(readDismissed(5)).toEqual([]);
  });

  it("drops ids that are gone so a recurring problem shows again", () => {
    const current = [asAlert("sales", apiAlert("overdue-invoice-1", "HIGH", null))];
    const dismissed = ["sales:overdue-invoice-1", "sales:overdue-invoice-2", "inventory:out-of-stock-3"];
    expect(pruneDismissed(dismissed, current, ["sales", "inventory"])).toEqual(["sales:overdue-invoice-1"]);
  });

  it("keeps ids of a service that did not load", () => {
    const dismissed = ["sales:overdue-invoice-2", "inventory:out-of-stock-3"];
    expect(pruneDismissed(dismissed, [], ["inventory"])).toEqual(["sales:overdue-invoice-2"]);
  });
});

describe("helpers", () => {
  it("follows only internal links", () => {
    expect(safeAlertLink("/payments")).toBe("/payments");
    expect(safeAlertLink("https://evil.example")).toBe("/");
    expect(safeAlertLink("//evil.example")).toBe("/");
    expect(safeAlertLink("javascript:alert(1)")).toBe("/");
  });

  it("formats a relative age", () => {
    const now = new Date(2026, 11, 6, 10, 0, 0);
    expect(relativeAge("2026-12-03", "en-GB", now)).toBe("3 days ago");
    expect(relativeAge("2026-12-05", "en-GB", now)).toBe("yesterday");
    expect(relativeAge(new Date(2026, 11, 6, 8, 0, 0).toISOString(), "en-GB", now)).toBe("2 hours ago");
    expect(relativeAge(null, "en-GB", now)).toBe("");
  });
});
