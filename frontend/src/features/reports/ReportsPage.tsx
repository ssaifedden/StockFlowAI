import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { BarChart3, Download, RefreshCw } from "lucide-react";
import axios from "axios";
import { downloadReport, erpApi } from "../../lib/erpApi";
import { queryKeys } from "../../lib/queryKeys";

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
const money = (value: unknown, currency = "MAD") =>
  Number(value ?? 0).toLocaleString(undefined, { style: "currency", currency, maximumFractionDigits: 2 });
function message(error: unknown) {
  if (axios.isAxiosError(error)) {
    const status = error.response?.status;
    const data = error.response?.data as { detail?: string; message?: string } | undefined;
    const detail = data?.detail ?? data?.message;
    if (status === 401) return "Your session is no longer valid. Sign in again.";
    if (status === 403)
      return detail ?? "Your account is authenticated but does not have permission to view this report.";
    if (status === 502 || status === 503 || status === 504)
      return "The Reporting service is temporarily unavailable. Check that the microservices stack is healthy.";
    return detail ?? `Request failed${status ? ` (HTTP ${status})` : ""}: ${error.message}`;
  }
  return "Report could not be loaded.";
}

export default function ReportsPage() {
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
    { name: "Sales overview", query: sales },
    { name: "Inventory summary", query: inventory },
    { name: "Purchases summary", query: purchases },
    { name: "Sales trends", query: trends },
    { name: "Top products", query: top },
  ];
  const errors = reportSections.filter((section) => section.query.isError);
  const maxTrend = Math.max(1, ...(trends.data?.results ?? []).map((x) => Number(x.invoiced)));
  const summary = useMemo(
    () => [
      ["Invoiced", sales.data ? money(sales.data.invoiced, sales.data.currency) : "—"],
      ["Collected", sales.data ? money(sales.data.collected, sales.data.currency) : "—"],
      ["Outstanding", sales.data ? money(sales.data.outstanding, sales.data.currency) : "—"],
      ["Invoices", sales.data?.invoice_count ?? "—"],
    ],
    [sales.data],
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
          <p className="text-sm font-medium text-slate-500">Business intelligence</p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-slate-950">Reports & analytics</h1>
          <p className="mt-1 text-sm text-slate-500">
            Sales, inventory and procurement activity from the reporting service.
          </p>
        </div>
        <button
          className="btn-secondary"
          onClick={() => queries.forEach((q) => void q.refetch())}
          disabled={queries.some((q) => q.isFetching)}
        >
          <RefreshCw size={15} /> Refresh reports
        </button>
      </header>
      <section className="card flex flex-wrap items-end gap-3 p-4">
        <label className="text-xs font-medium text-slate-500">
          From
          <input
            type="date"
            value={range.date_from}
            max={range.date_to}
            onChange={(e) => setRange((r) => ({ ...r, date_from: e.target.value }))}
            className="mt-1 block rounded-lg border border-slate-200 px-3 py-2 text-sm text-slate-800"
          />
        </label>
        <label className="text-xs font-medium text-slate-500">
          To
          <input
            type="date"
            value={range.date_to}
            min={range.date_from}
            max={today}
            onChange={(e) => setRange((r) => ({ ...r, date_to: e.target.value }))}
            className="mt-1 block rounded-lg border border-slate-200 px-3 py-2 text-sm text-slate-800"
          />
        </label>
        <span className="text-xs text-slate-400">Reporting projections may be eventually consistent.</span>
      </section>
      {errors.length > 0 && (
        <div role="alert" className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
          <p className="font-semibold">{errors.length} report section(s) could not load</p>
          <p className="mt-1 text-amber-800">
            Each section reports its own API error so you can distinguish permissions from service availability.
          </p>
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
                  Retry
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
          <h2 className="font-semibold text-slate-900">Daily revenue</h2>
          <p className="mt-1 text-xs text-slate-500">Invoice totals by day</p>
          {trends.isLoading ? (
            <p className="py-12 text-center text-sm text-slate-400">Loading…</p>
          ) : !trends.data?.results.length ? (
            <p className="py-12 text-center text-sm text-slate-400">No invoice activity in this date range.</p>
          ) : (
            <div className="mt-5 flex h-48 items-end gap-1 border-b border-l border-slate-100 px-2">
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
          <h2 className="font-semibold text-slate-900">Inventory movements</h2>
          <p className="mt-1 text-xs text-slate-500">Movement-based reporting for selected dates</p>
          <div className="mt-5 grid grid-cols-2 gap-4">
            {[
              ["Units received", inventory.data?.units_received],
              ["Units issued", inventory.data?.units_issued],
              ["Net adjustment", inventory.data?.net_adjustment],
              ["Transferred", inventory.data?.transferred_units],
              ["Count variance", inventory.data?.stock_count_variance_net],
              ["Products touched", inventory.data?.tracked_products],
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
              <h2 className="font-semibold text-slate-900">Top selling products</h2>
              <p className="mt-1 text-xs text-slate-500">Ranked by quantity sold</p>
            </div>
            <BarChart3 size={18} className="text-slate-400" />
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs text-slate-500">
                <tr>
                  <th className="px-5 py-3">Product</th>
                  <th className="px-3 py-3">Qty</th>
                  <th className="px-5 py-3 text-right">Sales</th>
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
                    <td className="px-5 py-3 text-right">{money(row.sales_total)}</td>
                  </tr>
                ))}
                {!top.isLoading && !top.data?.results.length && (
                  <tr>
                    <td colSpan={3} className="px-5 py-8 text-center text-slate-400">
                      No product sales in this period.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </article>
        <article className="card p-5">
          <h2 className="font-semibold text-slate-900">Purchases overview</h2>
          <p className="mt-1 text-xs text-slate-500">Purchase activity and supplier returns</p>
          <div className="mt-5 grid grid-cols-2 gap-4">
            {[
              ["Orders", purchases.data?.order_count],
              ["Approved", purchases.data?.approved_order_count],
              ["Cancelled", purchases.data?.cancelled_order_count],
              ["Goods receipts", purchases.data?.goods_receipt_count],
              ["Supplier returns", purchases.data?.supplier_return_count],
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
            <p className="text-xs font-medium text-slate-500">Order totals by currency</p>
            {(purchases.data?.ordered_totals_by_currency ?? []).map((row) => (
              <div key={row.currency} className="mt-2 flex justify-between text-sm">
                <span>
                  {row.currency} · {row.order_count} orders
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
            <h2 className="font-semibold text-slate-900">Export reports</h2>
            <p className="mt-1 text-xs text-slate-500">Download Excel workbooks for operational review.</p>
          </div>
          <div className="flex flex-wrap gap-2">
            {(["sales", "inventory", "purchases"] as const).map((kind) => (
              <button key={kind} className="btn-secondary" disabled={!!exporting} onClick={() => void exportFile(kind)}>
                <Download size={15} />
                {exporting === kind ? "Preparing…" : `Export ${kind}`}
              </button>
            ))}
          </div>
        </div>
      </section>
    </div>
  );
}
