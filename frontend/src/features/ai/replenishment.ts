/** Types and pure helpers for the AI insights (replenishment) page. No React here, so it is easy to test. */
import axios from "axios";
import { formatNumber } from "../../lib/format";
import { currentIntlLocale } from "../../lib/i18n";
import type { MessageKey, TranslateVars } from "../../lib/i18n";
import type { Tone } from "../../components/StatusBadge";

export type Risk = "HIGH" | "MEDIUM" | "LOW" | "NO_DEMAND";
export type LeadTimeSource = "MEASURED" | "SUPPLIER" | "DEFAULT";

export interface ReplenishmentItem {
  product_id: number;
  sku: string;
  product_name: string;
  unit: string;
  on_hand: number;
  on_order: number;
  minimum_stock: number;
  avg_daily_demand: number;
  weekly_demand: number;
  days_of_stock: number | null;
  lead_time_days: number;
  lead_time_source: LeadTimeSource;
  lead_time_samples: number;
  safety_stock: number;
  reorder_point: number;
  suggested_quantity: number;
  risk: Risk;
  supplier_id: number | null;
  supplier_name: string | null;
  unit_cost: number | null;
  suggested_value: number | null;
  model: string;
  wape: number | null;
  reasons: string[];
}

export interface ReplenishmentReport {
  generated_at: string;
  model_version: string;
  service_level: number;
  review_days: number;
  history_days: number;
  currency: string;
  summary: {
    products: number;
    high_risk: number;
    medium_risk: number;
    suggested_lines: number;
    suggested_value: number;
  };
  items: ReplenishmentItem[];
}

export interface ForecastReport {
  product_id: number;
  generated_at: string;
  horizon_days: number;
  model: string;
  history: { date: string; quantity: number }[];
  forecast: { date: string; quantity: number; lower: number; upper: number }[];
  models: { name: string; wape: number | null; selected: boolean }[];
  evidence: {
    history_days: number;
    total_demand: number;
    active_days: number;
    weekly_demand: number;
    holdout_days: number;
  };
  ml_model?: MlModelInfo;
}

export interface MlModelInfo {
  name: string;
  available: boolean;
  trained_products: number;
  training_samples: number;
  feature_importance: Record<string, number>;
}

/** The features the model relies on most, largest first (for a one-line explanation). */
export function topFeatures(info: MlModelInfo | undefined, count = 3): string[] {
  if (!info?.available) return [];
  return Object.entries(info.feature_importance)
    .sort((a, b) => b[1] - a[1])
    .slice(0, count)
    .map(([name]) => name);
}

export type Translate = (key: MessageKey, vars?: TranslateVars) => string;

export const riskTones: Record<Risk, Tone> = {
  HIGH: "danger",
  MEDIUM: "warning",
  LOW: "success",
  NO_DEMAND: "neutral",
};

/** Translate `${prefix}.${code}`; unknown codes (newer backend) fall back to a readable version of the code. */
export function labelFor(t: Translate, prefix: string, code: string, vars?: TranslateVars): string {
  const key = `${prefix}.${code}`;
  const label = t(key as MessageKey, vars);
  return label === key ? code.replaceAll("_", " ").toLowerCase() : label;
}

/** Round to `digits` decimals, then format in the UI language. */
export function formatQty(value: number | null | undefined, digits = 1): string {
  const amount = Number(value ?? 0);
  const factor = 10 ** digits;
  return formatNumber(Math.round((Number.isFinite(amount) ? amount : 0) * factor) / factor);
}

export function formatPercent(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return new Intl.NumberFormat(currentIntlLocale(), { style: "percent", maximumFractionDigits: 0 }).format(value);
}

export function canOrder(item: ReplenishmentItem): boolean {
  return item.suggested_quantity > 0 && item.supplier_id !== null;
}

export type RiskFilter = "all" | "toOrder" | "high";

export function filterItems(items: ReplenishmentItem[], filter: RiskFilter): ReplenishmentItem[] {
  if (filter === "toOrder") return items.filter((item) => item.suggested_quantity > 0);
  if (filter === "high") return items.filter((item) => item.risk === "HIGH");
  return items;
}

/** "10 d · measured on 3 receipts" / "supplier setting" / "assumed". */
export function leadTimeLabel(item: ReplenishmentItem, t: Translate): string {
  const source = labelFor(t, "ai.leadTime", item.lead_time_source, { count: item.lead_time_samples });
  return t("ai.leadTime.value", { days: item.lead_time_days, source });
}

/** Parse the quantity typed by the user; anything invalid or below 1 means "do not order". */
export function parseQuantity(value: string | undefined, fallback: number): number {
  if (value === undefined) return fallback;
  const quantity = Number(value.replace(",", "."));
  return Number.isFinite(quantity) && quantity > 0 ? quantity : 0;
}

/** Line value from the (possibly edited) quantity; null when the unit cost is unknown. */
export function lineValue(item: ReplenishmentItem, quantity: number): number | null {
  return item.unit_cost === null ? null : quantity * item.unit_cost;
}

/** Plain-language explanation of the suggestion, one sentence per line, built only from the API numbers. */
export function buildExplanation(
  item: ReplenishmentItem,
  t: Translate,
  context: { historyDays: number; reviewDays: number; quantity?: number },
): string[] {
  const unit = item.unit;
  const quantity = context.quantity ?? item.suggested_quantity;
  const lines: string[] = [];

  if (item.risk === "NO_DEMAND" || item.avg_daily_demand <= 0) {
    lines.push(t("ai.explain.noDemand", { days: context.historyDays }));
  } else {
    lines.push(
      t("ai.explain.demand", {
        weekly: formatQty(item.weekly_demand),
        unit,
        daily: formatQty(item.avg_daily_demand, 2),
      }),
    );
  }

  const source = labelFor(t, "ai.leadTime", item.lead_time_source, { count: item.lead_time_samples });
  lines.push(t("ai.explain.leadTime", { days: item.lead_time_days, source }));

  lines.push(
    t("ai.explain.reorderPoint", {
      rop: formatQty(item.reorder_point),
      demand: formatQty(Math.max(item.reorder_point - item.safety_stock, 0)),
      ss: formatQty(item.safety_stock),
    }),
  );

  const position = item.on_hand + item.on_order;
  lines.push(
    item.days_of_stock === null
      ? t("ai.explain.positionNoCover", {
          onHand: formatQty(item.on_hand),
          onOrder: formatQty(item.on_order),
          position: formatQty(position),
        })
      : t("ai.explain.position", {
          onHand: formatQty(item.on_hand),
          onOrder: formatQty(item.on_order),
          position: formatQty(position),
          days: formatQty(item.days_of_stock),
        }),
  );

  lines.push(
    quantity > 0
      ? t("ai.explain.suggest", {
          qty: formatQty(quantity, 0),
          unit,
          lead: item.lead_time_days,
          review: context.reviewDays,
        })
      : t("ai.explain.noOrder"),
  );

  const model = labelFor(t, "ai.model", item.model);
  lines.push(
    item.wape === null
      ? t("ai.explain.noAccuracy", { model })
      : t("ai.explain.accuracy", { model, wape: formatPercent(item.wape) }),
  );
  return lines;
}

export interface DraftOrder {
  supplierId: number;
  supplierName: string;
  productIds: number[];
  value: number;
  body: {
    supplier_id: number;
    order_number: string;
    order_date: string;
    expected_delivery_date: string;
    currency: string;
    discount: string;
    notes: string;
    items: { product_id: number; quantity: string; unit_cost: string }[];
  };
}

function addDays(isoDate: string, days: number): string {
  const [year, month, day] = isoDate.split("-").map(Number);
  const date = new Date(Date.UTC(year, month - 1, day + days));
  return date.toISOString().slice(0, 10);
}

/**
 * Group the selected rows by supplier into one DRAFT purchase-order body each,
 * using the same shape as the Purchases page. Rows without a supplier or with
 * a quantity of 0 are skipped. Unknown unit costs are sent as 0.00 so the
 * buyer fills them in before submitting.
 */
export function buildDraftOrders(
  items: ReplenishmentItem[],
  options: {
    selected: ReadonlySet<number>;
    quantities: Record<number, string>;
    /** Local `YYYY-MM-DD`. */
    today: string;
    currency: string;
    notes: string;
    /** Unique suffix for generated order numbers, e.g. the last digits of Date.now(). */
    uniqueSuffix: string;
  },
): DraftOrder[] {
  const bySupplier = new Map<number, DraftOrder>();
  const stamp = options.today.replaceAll("-", "");
  for (const item of items) {
    if (!options.selected.has(item.product_id) || item.supplier_id === null) continue;
    const quantity = parseQuantity(options.quantities[item.product_id], item.suggested_quantity);
    if (quantity <= 0) continue;
    let draft = bySupplier.get(item.supplier_id);
    if (!draft) {
      draft = {
        supplierId: item.supplier_id,
        supplierName: item.supplier_name ?? `#${item.supplier_id}`,
        productIds: [],
        value: 0,
        body: {
          supplier_id: item.supplier_id,
          order_number: `BC-IA-${stamp}-${options.uniqueSuffix}-${item.supplier_id}`,
          order_date: options.today,
          expected_delivery_date: options.today,
          currency: options.currency || "MAD",
          discount: "0.00",
          notes: options.notes,
          items: [],
        },
      };
      bySupplier.set(item.supplier_id, draft);
    }
    draft.productIds.push(item.product_id);
    draft.value += lineValue(item, quantity) ?? 0;
    draft.body.items.push({
      product_id: item.product_id,
      quantity: String(quantity),
      unit_cost: (item.unit_cost ?? 0).toFixed(2),
    });
    // Expected delivery = the longest lead time among the order's lines.
    const expected = addDays(options.today, item.lead_time_days);
    if (expected > draft.body.expected_delivery_date) draft.body.expected_delivery_date = expected;
  }
  return Array.from(bySupplier.values());
}

export interface ChartPoint {
  date: string;
  history?: number;
  forecast?: number;
  band?: [number, number];
}

/** One series for the chart: history first, then the forecast with its 80 % band. */
export function buildForecastSeries(history: ForecastReport["history"], forecast: ForecastReport["forecast"]) {
  const points = new Map<string, ChartPoint>();
  for (const row of history) points.set(row.date, { date: row.date, history: row.quantity });
  for (const row of forecast) {
    const point = points.get(row.date) ?? { date: row.date };
    point.forecast = row.quantity;
    point.band = [row.lower, row.upper];
    points.set(row.date, point);
  }
  return Array.from(points.values()).sort((a, b) => a.date.localeCompare(b.date));
}

/** True when the ai-service is not deployed or not reachable (network error, 404, 502–504). */
export function isServiceUnavailable(error: unknown): boolean {
  if (!axios.isAxiosError(error)) return false;
  const status = error.response?.status;
  return status === undefined || status === 404 || status === 502 || status === 503 || status === 504;
}
