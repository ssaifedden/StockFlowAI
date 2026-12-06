/** Pure alert logic: merge and sort, messages, dismissed ids, permissions. No React here. */
import { formatMoney, formatNumber } from "../../lib/format";
import type { MessageKey, TranslateVars } from "../../lib/i18n";
import type { Alert, AlertNames, AlertService, AlertSeverity, AlertsResponse } from "./types";

export type Translate = (key: MessageKey, vars?: TranslateVars) => string;

export const ALERT_SERVICES: readonly AlertService[] = ["inventory", "sales", "purchases"];

/** Permission that opens each service's alerts endpoint. */
export const ALERT_PERMISSIONS: Record<AlertService, string> = {
  inventory: "VIEW_STOCK",
  sales: "VIEW_INVOICES",
  purchases: "VIEW_PURCHASES",
};

/** Services whose alerts the user may read, in a fixed order. */
export function alertServicesFor(can: (permission?: string) => boolean): AlertService[] {
  return ALERT_SERVICES.filter((service) => can(ALERT_PERMISSIONS[service]));
}

const SEVERITY_RANK: Record<AlertSeverity, number> = { HIGH: 0, MEDIUM: 1, LOW: 2 };

function severityRank(severity: string): number {
  return SEVERITY_RANK[severity as AlertSeverity] ?? 3;
}

function sinceTime(since: string | null): number {
  if (!since) return Number.POSITIVE_INFINITY;
  const time = Date.parse(since);
  return Number.isNaN(time) ? Number.POSITIVE_INFINITY : time;
}

/** HIGH, then MEDIUM, then LOW; inside a severity, oldest `since` first; missing `since` last. */
export function compareAlerts(a: Alert, b: Alert): number {
  return (
    severityRank(a.severity) - severityRank(b.severity) ||
    sinceTime(a.since) - sinceTime(b.since) ||
    a.key.localeCompare(b.key)
  );
}

/** The dismissal key: ids are only stable inside one service, so the service is part of the key. */
export function alertKey(service: AlertService, id: string): string {
  return `${service}:${id}`;
}

/** Merges the responses that loaded (undefined = not loaded) into one sorted list. */
export function mergeAlerts(responses: Partial<Record<AlertService, AlertsResponse | undefined>>): Alert[] {
  const merged: Alert[] = [];
  for (const service of ALERT_SERVICES) {
    for (const alert of responses[service]?.alerts ?? []) {
      merged.push({ ...alert, data: alert.data ?? {}, service, key: alertKey(service, alert.id) });
    }
  }
  return merged.sort(compareAlerts);
}

export function countBySeverity(alerts: Alert[]): Record<AlertSeverity, number> {
  const counts: Record<AlertSeverity, number> = { HIGH: 0, MEDIUM: 0, LOW: 0 };
  for (const alert of alerts) if (alert.severity in counts) counts[alert.severity] += 1;
  return counts;
}

/** Only internal routes are followed; anything else falls back to the dashboard. */
export function safeAlertLink(link: string | null | undefined): string {
  return typeof link === "string" && link.startsWith("/") && !link.startsWith("//") ? link : "/";
}

// ---------------------------------------------------------------- names

interface NamedProduct {
  id: number;
  name: string;
  sku?: string | null;
}
interface NamedSupplier {
  id: number;
  name: string;
}

function idLabel(id: unknown): string {
  return id === null || id === undefined || id === "" ? "#?" : `#${String(id)}`;
}

/** "Name (SKU)" for products and "Name" for suppliers, falling back to "#id". */
export function buildAlertNames(products: NamedProduct[] = [], suppliers: NamedSupplier[] = []): AlertNames {
  const productById = new Map(products.map((product) => [String(product.id), product]));
  const supplierById = new Map(suppliers.map((supplier) => [String(supplier.id), supplier]));
  return {
    product: (id) => {
      const product = productById.get(String(id));
      if (!product) return idLabel(id);
      return product.sku ? `${product.name} (${product.sku})` : product.name;
    },
    supplier: (id) => supplierById.get(String(id))?.name ?? idLabel(id),
  };
}

// ---------------------------------------------------------------- messages

function text(value: unknown): string {
  return value === null || value === undefined ? "" : String(value);
}

function days(t: Translate, value: unknown): string {
  const count = Number(value);
  if (!Number.isFinite(count)) return t("alerts.days.other", { count: "?" });
  return count === 1 ? t("alerts.days.one") : t("alerts.days.other", { count: formatNumber(count) });
}

function money(t: Translate, amount: unknown, currency: unknown): string {
  if (amount === null || amount === undefined || amount === "") return t("alerts.amountUnknown");
  return formatMoney(text(amount), text(currency) || "MAD");
}

function sagaVars(data: Record<string, unknown>): TranslateVars {
  return {
    process: text(data.saga_type) || "?",
    aggregate: text(data.aggregate_type) || "?",
    aggregateId: text(data.aggregate_id) || "?",
    attempts: text(data.attempts) || "0",
    status: text(data.status) || "?",
  };
}

/** Translated, human message for one alert. The API sends no text, only `type` and `data`. */
export function alertMessage(alert: Pick<Alert, "type" | "data">, t: Translate, names: AlertNames): string {
  const data = alert.data ?? {};
  switch (alert.type) {
    case "OUT_OF_STOCK":
    case "LOW_STOCK":
      return t(alert.type === "OUT_OF_STOCK" ? "alerts.type.OUT_OF_STOCK" : "alerts.type.LOW_STOCK", {
        product: names.product(data.product_id),
        warehouse: text(data.warehouse_name) || idLabel(data.warehouse_id),
        quantity: formatNumber(text(data.quantity)),
        minimum: formatNumber(text(data.minimum_stock)),
      });
    case "OVERDUE_INVOICE":
      return t("alerts.type.OVERDUE_INVOICE", {
        number: text(data.invoice_number) || idLabel(data.invoice_id),
        customer: text(data.customer_name) || t("alerts.unknownCustomer"),
        days: days(t, data.days_overdue),
        amount: money(t, data.outstanding, data.currency),
      });
    case "FAILED_SAGA":
      return t("alerts.type.FAILED_SAGA", sagaVars(data));
    case "STUCK_SAGA":
      return t("alerts.type.STUCK_SAGA", sagaVars(data));
    case "SUPPLIER_INVOICE_TO_REVIEW":
      return t("alerts.type.SUPPLIER_INVOICE_TO_REVIEW", {
        number: text(data.invoice_number) || idLabel(data.draft_id),
        supplier:
          data.supplier_id === null || data.supplier_id === undefined
            ? t("alerts.unknownSupplier")
            : names.supplier(data.supplier_id),
        amount: money(t, data.total, data.currency),
        days: days(t, data.age_days),
      });
    default:
      return t("alerts.type.unknown", { type: text(alert.type) });
  }
}

/** Extra technical line, e.g. the last error of a failed saga. */
export function alertDetail(alert: Pick<Alert, "type" | "data">): string | null {
  if (alert.type !== "FAILED_SAGA" && alert.type !== "STUCK_SAGA") return null;
  const error = text(alert.data?.last_error).trim();
  return error || null;
}

/** "3 days ago", "yesterday", "in 2 hours"… in the given Intl locale. Empty when unknown. */
export function relativeAge(since: string | null, locale: string, now: Date = new Date()): string {
  if (!since) return "";
  const format = new Intl.RelativeTimeFormat(locale, { numeric: "auto" });
  const dateOnly = /^\d{4}-\d{2}-\d{2}$/.exec(since);
  if (dateOnly) {
    const [year, month, day] = since.split("-").map(Number);
    const then = new Date(year, month - 1, day);
    const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
    return relativeDays(format, Math.round((then.getTime() - today.getTime()) / 86_400_000));
  }
  const time = Date.parse(since);
  if (Number.isNaN(time)) return "";
  const seconds = Math.round((time - now.getTime()) / 1000);
  if (Math.abs(seconds) < 60) return format.format(0, "second");
  if (Math.abs(seconds) < 3600) return format.format(Math.round(seconds / 60), "minute");
  if (Math.abs(seconds) < 86_400) return format.format(Math.round(seconds / 3600), "hour");
  return relativeDays(format, Math.round(seconds / 86_400));
}

function relativeDays(format: Intl.RelativeTimeFormat, dayCount: number): string {
  if (Math.abs(dayCount) < 30) return format.format(dayCount, "day");
  if (Math.abs(dayCount) < 365) return format.format(Math.round(dayCount / 30), "month");
  return format.format(Math.round(dayCount / 365), "year");
}

// ---------------------------------------------------------------- dismissed ids

const DISMISSED_PREFIX = "stockflow-dismissed-alerts";

export function dismissedStorageKey(userId: number | string | null | undefined): string {
  return `${DISMISSED_PREFIX}:${userId ?? "anonymous"}`;
}

export function parseDismissed(raw: string | null): string[] {
  if (!raw) return [];
  try {
    const value: unknown = JSON.parse(raw);
    return Array.isArray(value) ? value.filter((item): item is string => typeof item === "string") : [];
  } catch {
    return [];
  }
}

export function readDismissed(userId: number | string | null | undefined, storage: Storage = localStorage): string[] {
  try {
    return parseDismissed(storage.getItem(dismissedStorageKey(userId)));
  } catch {
    return [];
  }
}

export function writeDismissed(
  userId: number | string | null | undefined,
  keys: string[],
  storage: Storage = localStorage,
): void {
  try {
    const unique = Array.from(new Set(keys));
    if (unique.length === 0) storage.removeItem(dismissedStorageKey(userId));
    else storage.setItem(dismissedStorageKey(userId), JSON.stringify(unique));
  } catch {
    /* Storage full or blocked: dismissal only lasts for this page. */
  }
}

/**
 * Drops dismissed keys whose alert is gone, so a problem that is solved and comes back shows again.
 * Keys of services that did not load this time are kept: a failing service must not undo dismissals.
 */
export function pruneDismissed(dismissed: string[], alerts: Alert[], loadedServices: AlertService[]): string[] {
  const present = new Set(alerts.map((alert) => alert.key));
  const loaded = new Set<string>(loadedServices);
  return dismissed.filter((key) => {
    const service = key.slice(0, key.indexOf(":"));
    return !loaded.has(service) || present.has(key);
  });
}
