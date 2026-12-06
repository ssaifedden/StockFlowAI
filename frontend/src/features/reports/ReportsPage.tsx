import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { BarChart3, Download, RefreshCw } from "lucide-react";
import axios from "axios";
import { downloadReport, erpApi } from "../../lib/erpApi";
import { queryKeys } from "../../lib/queryKeys";
import { formatMoney } from "../../lib/format";
import { translate, useLanguage } from "../../lib/i18n";
import type { MessageKey } from "../../lib/i18n";

type Range = { date_from: string; date_to: string };
type Sales = {
  invoice_count: number;
  invoiced: string;
  collected: string;
  outstanding: string;
  subtotal: string;
  discounts: string;
  tax: string;
  currency: string;
  projection?: string;
};
type Inventory = {
  units_received: string;
  units_issued: string;
  net_adjustment: string;
  transferred_units: string;
  stock_count_variance_net: string;
  tracked_products: number;
  projection?: string;
  note?: string;
};
type Purchases = {
  order_count: number;
  approved_order_count: number;
  cancelled_order_count: number;
  goods_receipt_count: number;
  supplier_return_count: number;
  ordered_totals_by_currency: { currency: string; total: string; order_count: number }[];
  projection?: string;
};
type Trend = { period: string; invoice_count: number; invoiced: string };
type TopProduct = { product_id: number; product_name: string; sku: string; quantity_sold: string; sales_total: string };
function localDate(date: Date) {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}
const today = localDate(new Date());
const monthAgoDate = new Date();
monthAgoDate.setDate(monthAgoDate.getDate() - 29);
const monthAgo = localDate(monthAgoDate);
const money = (value: unknown, currency = "MAD") => formatMoney(Number(value ?? 0), currency);
function message(error: unknown) {
  if (axios.isAxiosError(error)) {
    const status = error.response?.status;
    const data = error.response?.data as { detail?: string; message?: string } | undefined;
    const detail = data?.detail ?? data?.message;
    if (status === 401) return translate("reports.error.session");
    if (status === 403) return detail ?? translate("reports.error.forbidden");
    if (status === 502 || status === 503 || status === 504) return translate("reports.error.unavailable");
    return (
      detail ??
      (status
        ? translate("reports.error.requestFailedStatus", { status, message: error.message })
        : translate("reports.error.requestFailed", { message: error.message }))
    );
  }
  return translate("reports.error.generic");
}

export default function ReportsPage() {
  const { t } = useLanguage();
  const [range, setRange] = useState<Range>({ date_from: monthAgo, date_to: today });
  const [exporting, setExporting] = useState("");
  const valid = range.date_from <= range.date_to;
  const sales = useQuery({
    queryKey: queryKeys.reports.salesOverview(range),
    queryFn: () => erpApi.reports.salesOverview<Sales>(range),
    enabled: valid,
  });
  const inventory = useQuery({
    queryKey: [...queryKeys.reports.inventorySummary, range],
    queryFn: () => erpApi.reports.inventorySummary<Inventory>(range),
    enabled: valid,
  });
  const purchases = useQuery({
    queryKey: queryKeys.reports.purchasesSummary(range),
    queryFn: () => erpApi.reports.purchasesSummary<Purchases>(range),
    enabled: valid,
  });
  const trends = useQuery({
    queryKey: queryKeys.reports.salesTrends({ ...range, period: "day" }),
    queryFn: () => erpApi.reports.salesTrends<{ results: Trend[] }>({ ...range, period: "day" }),
    enabled: valid,
  });
  const top = useQuery({
    queryKey: queryKeys.reports.topProducts(range),
    queryFn: () => erpApi.reports.topSellingProducts<{ results: TopProduct[] }>({ ...range, limit: 10 }),
    enabled: valid,
  });
  const queries = [sales, inventory, purchases, trends, top];
  const reportSections = [
    { name: t("reports.section.salesOverview"), query: sales },
    { name: t("reports.section.inventorySummary"), query: inventory },
    { name: t("reports.section.purchasesSummary"), query: purchases },
    { name: t("reports.section.salesTrends"), query: trends },
    { name: t("reports.section.topProducts"), query: top },
  ];
  const errors = reportSections.filter((section) => section.query.isError);
  const maxTrend = Math.max(1, ...(trends.data?.results ?? []).map((x) => Number(x.invoiced)));
  const summary = useMemo(
    () => [
      [t("reports.kpi.invoiced"), sales.data ? money(sales.data.invoiced, sales.data.currency) : "—"],
      [t("reports.kpi.collected"), sales.data ? money(sales.data.collected, sales.data.currency) : "—"],
      [t("reports.kpi.outstanding"), sales.data ? money(sales.data.outstanding, sales.data.currency) : "—"],
      [t("reports.kpi.invoices"), sales.data?.invoice_count ?? "—"],
    ],
    [sales.data, t],
  );
  async function exportFile(kind: "sales" | "inventory" | "purchases") {
    setExporting(kind);
    try {
      const blob = await downloadReport(kind, range);
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `stockflow-${kind}-${range.date_from}-${range.date_to}.xlsx`;
      link.click();
      URL.revokeObjectURL(url);
    } catch (error) {
      window.alert(message(error));
    } finally {
      setExporting("");
    }
  }
  return (
    <div className="space-y-6">
      <header className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <p className="text-sm font-medium text-slate-500">{t("reports.kicker")}</p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-slate-950">{t("reports.title")}</h1>
          <p className="mt-1 text-sm text-slate-500">{t("reports.subtitle")}</p>
        </div>
        <button
          className="btn-secondary"
          onClick={() => queries.forEach((q) => void q.refetch())}
          disabled={queries.some((q) => q.isFetching)}
        >
          <RefreshCw size={15} /> {t("reports.refresh")}
        </button>
      </header>
      <section className="card flex flex-wrap items-end gap-3 p-4">
        <label className="text-xs font-medium text-slate-500">
          {t("reports.from")}
          <input
            type="date"
            value={range.date_from}
            max={range.date_to}
            onChange={(e) => setRange((r) => ({ ...r, date_from: e.target.value }))}
            className="mt-1 block rounded-lg border border-slate-200 px-3 py-2 text-sm text-slate-800"
          />
        </label>
        <label className="text-xs font-medium text-slate-500">
          {t("reports.to")}
          <input
            type="date"
            value={range.date_to}
            min={range.date_from}
            max={today}
            onChange={(e) => setRange((r) => ({ ...r, date_to: e.target.value }))}
            className="mt-1 block rounded-lg border border-slate-200 px-3 py-2 text-sm text-slate-800"
          />
        </label>
        <span className="text-xs text-slate-400">{t("reports.consistencyNote")}</span>
      </section>
      {errors.length > 0 && (
        <div role="alert" className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
          <p className="font-semibold">{t("reports.errorsTitle", { count: errors.length })}</p>
          <p className="mt-1 text-amber-800">{t("reports.errorsHint")}</p>
          <ul className="mt-3 space-y-2">
            {errors.map(({ name, query }) => (
              <li
                key={name}
                className="flex flex-wrap items-start justify-between gap-2 border-t border-amber-200 pt-2"
              >
                <span>
                  <strong>{name}:</strong> {message(query.error)}
                </span>
                <button
                  type="button"
                  className="shrink-0 font-semibold underline underline-offset-2"
                  onClick={() => void query.refetch()}
                >
                  {t("common.retry")}
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
      <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {summary.map(([label, value]) => (
          <article className="card p-5" key={label}>
            <p className="text-sm text-slate-500">{label}</p>
            <p className="mt-3 text-2xl font-semibold text-slate-950">{sales.isLoading ? "…" : value}</p>
          </article>
        ))}
      </section>
      <section className="grid gap-5 xl:grid-cols-2">
        <article className="card p-5">
          <h2 className="font-semibold text-slate-900">{t("reports.dailyRevenue")}</h2>
          <p className="mt-1 text-xs text-slate-500">{t("reports.dailyRevenueHint")}</p>
          {trends.isLoading ? (
            <p className="py-12 text-center text-sm text-slate-400">{t("reports.loading")}</p>
          ) : !trends.data?.results.length ? (
            <p className="py-12 text-center text-sm text-slate-400">{t("reports.noInvoiceActivity")}</p>
          ) : (
            <div className="mt-5 flex h-48 items-end gap-1 border-b border-s border-slate-100 px-2">
              {trends.data.results.map((row) => (
                <div
                  key={row.period}
                  title={`${row.period}: ${money(row.invoiced)}`}
                  className="group flex h-full flex-1 items-end"
                >
                  <div
                    className="w-full rounded-t bg-brand-300 group-hover:bg-brand-600"
                    style={{ height: `${Math.max(2, (Number(row.invoiced) / maxTrend) * 100)}%` }}
                  />
                </div>
              ))}
            </div>
          )}
        </article>
        <article className="card p-5">
          <h2 className="font-semibold text-slate-900">{t("reports.inventoryMovements")}</h2>
          <p className="mt-1 text-xs text-slate-500">{t("reports.inventoryMovementsHint")}</p>
          <div className="mt-5 grid grid-cols-2 gap-4">
            {[
              [t("reports.inv.received"), inventory.data?.units_received],
              [t("reports.inv.issued"), inventory.data?.units_issued],
              [t("reports.inv.netAdjustment"), inventory.data?.net_adjustment],
              [t("reports.inv.transferred"), inventory.data?.transferred_units],
              [t("reports.inv.countVariance"), inventory.data?.stock_count_variance_net],
              [t("reports.inv.productsTouched"), inventory.data?.tracked_products],
            ].map(([label, value]) => (
              <div className="rounded-xl bg-slate-50 p-3" key={String(label)}>
                <p className="text-xs text-slate-500">{label}</p>
                <p className="mt-1 text-xl font-semibold text-slate-900">
                  {inventory.isLoading ? "…" : (value ?? "—")}
                </p>
              </div>
            ))}
          </div>
          {inventory.data?.note && <p className="mt-3 text-xs text-slate-400">{inventory.data.note}</p>}
        </article>
      </section>
      <section className="grid gap-5 xl:grid-cols-2">
        <article className="card overflow-hidden">
          <div className="flex items-center justify-between border-b border-slate-100 p-5">
            <div>
              <h2 className="font-semibold text-slate-900">{t("reports.topSelling")}</h2>
              <p className="mt-1 text-xs text-slate-500">{t("reports.topSellingHint")}</p>
            </div>
            <BarChart3 size={18} className="text-slate-400" />
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-start text-sm">
              <thead className="bg-slate-50 text-xs text-slate-500">
                <tr>
                  <th className="px-5 py-3">{t("reports.col.product")}</th>
                  <th className="px-3 py-3">{t("reports.col.qty")}</th>
                  <th className="px-5 py-3 text-end">{t("reports.col.sales")}</th>
                </tr>
              </thead>
              <tbody>
                {(top.data?.results ?? []).map((row) => (
                  <tr key={row.product_id} className="border-t border-slate-100">
                    <td className="px-5 py-3">
                      <p className="font-medium text-slate-800">{row.product_name}</p>
                      <p className="text-xs text-slate-400">{row.sku}</p>
                    </td>
                    <td className="px-3 py-3">{row.quantity_sold}</td>
                    <td className="px-5 py-3 text-end">{money(row.sales_total)}</td>
                  </tr>
                ))}
                {!top.isLoading && !top.data?.results.length && (
                  <tr>
                    <td colSpan={3} className="px-5 py-8 text-center text-slate-400">
                      {t("reports.noProductSales")}
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </article>
        <article className="card p-5">
          <h2 className="font-semibold text-slate-900">{t("reports.purchasesOverview")}</h2>
          <p className="mt-1 text-xs text-slate-500">{t("reports.purchasesOverviewHint")}</p>
          <div className="mt-5 grid grid-cols-2 gap-4">
            {[
              [t("reports.pur.orders"), purchases.data?.order_count],
              [t("reports.pur.approved"), purchases.data?.approved_order_count],
              [t("reports.pur.cancelled"), purchases.data?.cancelled_order_count],
              [t("reports.pur.goodsReceipts"), purchases.data?.goods_receipt_count],
              [t("reports.pur.supplierReturns"), purchases.data?.supplier_return_count],
            ].map(([label, value]) => (
              <div key={String(label)}>
                <p className="text-xs text-slate-500">{label}</p>
                <p className="mt-1 text-xl font-semibold text-slate-900">
                  {purchases.isLoading ? "…" : (value ?? "—")}
                </p>
              </div>
            ))}
          </div>
          <div className="mt-5 border-t border-slate-100 pt-4">
            <p className="text-xs font-medium text-slate-500">{t("reports.totalsByCurrency")}</p>
            {(purchases.data?.ordered_totals_by_currency ?? []).map((row) => (
              <div key={row.currency} className="mt-2 flex justify-between text-sm">
                <span>
                  {row.currency} · {t("reports.ordersCount", { count: row.order_count })}
                </span>
                <strong>{money(row.total, row.currency)}</strong>
              </div>
            ))}
          </div>
        </article>
      </section>
      <section className="card p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="font-semibold text-slate-900">{t("reports.exportTitle")}</h2>
            <p className="mt-1 text-xs text-slate-500">{t("reports.exportHint")}</p>
          </div>
          <div className="flex flex-wrap gap-2">
            {(["sales", "inventory", "purchases"] as const).map((kind) => (
              <button key={kind} className="btn-secondary" disabled={!!exporting} onClick={() => void exportFile(kind)}>
                <Download size={15} />
                {exporting === kind ? t("reports.preparing") : t(`reports.export.${kind}` as MessageKey)}
              </button>
            ))}
          </div>
        </div>
      </section>
    </div>
  );
}
