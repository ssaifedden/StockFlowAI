import { useQuery } from "@tanstack/react-query";
import { Activity, AlertTriangle, BrainCircuit, RefreshCw, TrendingUp } from "lucide-react";
import { erpApi } from "../../lib/erpApi";

interface StockForecastRow {
  product_id: number;
  product_name: string;
  sku: string;
  unit: string;
  on_hand: string;
  units_sold_in_lookback: string;
  average_daily_demand: string;
  projected_demand: string;
  days_of_cover: string | null;
  stockout_within_horizon: boolean;
  data_status: "AVAILABLE" | "INSUFFICIENT_HISTORY";
}
interface StockForecast {
  method: string;
  lookback_days: number;
  horizon_days: number;
  date_from: string;
  date_to: string;
  limitations: string[];
  results: StockForecastRow[];
}
interface RevenueForecast {
  method: string;
  lookback_days: number;
  horizon_days: number;
  data_status: "AVAILABLE" | "INSUFFICIENT_HISTORY";
  historical_invoice_revenue: string;
  average_daily_revenue: string | null;
  projected_revenue: string | null;
  limitations: string[];
}
const money = (value: string | null | undefined) =>
  value === null || value === undefined
    ? "—"
    : Number(value).toLocaleString(undefined, { style: "currency", currency: "MAD", maximumFractionDigits: 2 });
const quantity = (value: string | null | undefined) =>
  value === null || value === undefined ? "—" : Number(value).toLocaleString(undefined, { maximumFractionDigits: 2 });

export default function AIInsightsPage() {
  const stockQuery = useQuery({
    queryKey: ["reports", "ai", "stock-demand", 90, 30],
    queryFn: () => erpApi.reports.aiStockDemand<StockForecast>({ lookback_days: 90, horizon_days: 30 }),
  });
  const salesQuery = useQuery({
    queryKey: ["reports", "ai", "sales-revenue", 90, 30],
    queryFn: () => erpApi.reports.aiSalesRevenue<RevenueForecast>({ lookback_days: 90, horizon_days: 30 }),
  });
  const refreshing = stockQuery.isFetching || salesQuery.isFetching;
  const refresh = () => { void stockQuery.refetch(); void salesQuery.refetch(); };

  return (
    <div className="space-y-7">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
        <div>
          <div className="flex items-center gap-2 text-sm font-medium text-brand-700"><BrainCircuit size={17} /> StockFlowAI Intelligence</div>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-slate-950">Forecasts & insights</h1>
          <p className="mt-1 text-sm text-slate-500">Company-scoped baseline forecasts from your confirmed sales and issued invoices.</p>
        </div>
        <button type="button" onClick={refresh} disabled={refreshing} className="btn-secondary inline-flex items-center gap-2 disabled:opacity-60">
          <RefreshCw size={15} className={refreshing ? "animate-spin" : ""} /> Refresh forecasts
        </button>
      </div>

      {(stockQuery.isError || salesQuery.isError) && (
        <div role="alert" className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800">
          <span>One or more forecasts could not be loaded. Your account may not have the required stock or invoice report permission.</span>
          <button type="button" onClick={refresh} className="font-semibold underline underline-offset-2">Retry</button>
        </div>
      )}

      <section className="grid gap-4 md:grid-cols-2">
        <article className="card p-5">
          <div className="flex items-center justify-between">
            <div><p className="text-sm font-medium text-slate-500">Projected revenue · next 30 days</p><p className="mt-2 text-2xl font-semibold text-slate-950">{salesQuery.isLoading ? "…" : money(salesQuery.data?.projected_revenue)}</p></div>
            <span className="rounded-xl bg-emerald-50 p-3 text-emerald-700"><TrendingUp size={21}/></span>
          </div>
          <p className="mt-3 text-xs text-slate-500">Trailing 90-day average: {salesQuery.isLoading ? "…" : money(salesQuery.data?.average_daily_revenue)} per day</p>
          {salesQuery.data?.data_status === "INSUFFICIENT_HISTORY" && <p className="mt-3 text-sm text-amber-700">Not enough issued invoice history to produce a forecast.</p>}
        </article>
        <article className="card p-5">
          <div className="flex items-center justify-between">
            <div><p className="text-sm font-medium text-slate-500">Products at stockout risk</p><p className="mt-2 text-2xl font-semibold text-slate-950">{stockQuery.isLoading ? "…" : stockQuery.data?.results.filter((row) => row.stockout_within_horizon).length ?? "—"}</p></div>
            <span className="rounded-xl bg-amber-50 p-3 text-amber-700"><AlertTriangle size={21}/></span>
          </div>
          <p className="mt-3 text-xs text-slate-500">Estimated coverage of 30 days, based on confirmed sales demand.</p>
        </article>
      </section>

      <section className="card overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 p-5">
          <div><h2 className="font-semibold text-slate-900">Stock demand & depletion</h2><p className="mt-1 text-sm text-slate-500">Products sorted by estimated days of stock coverage.</p></div>
          <span className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-3 py-1 text-xs font-medium text-slate-600"><Activity size={13}/> 90-day baseline</span>
        </div>
        {stockQuery.isLoading ? <div className="p-8 text-center text-sm text-slate-500">Calculating stock demand…</div> :
          (stockQuery.data?.results.length ?? 0) === 0 ? <div className="p-8 text-center text-sm text-slate-500">No active products found for this company.</div> :
          <div className="overflow-x-auto">
            <table className="min-w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500"><tr>
                <th className="px-5 py-3 font-semibold">Product</th><th className="px-5 py-3 font-semibold">On hand</th><th className="px-5 py-3 font-semibold">Daily demand</th><th className="px-5 py-3 font-semibold">30-day demand</th><th className="px-5 py-3 font-semibold">Days of cover</th><th className="px-5 py-3 font-semibold">Signal</th>
              </tr></thead>
              <tbody className="divide-y divide-slate-100">
                {stockQuery.data!.results.map((row) => <tr key={row.product_id} className="hover:bg-slate-50/70">
                  <td className="px-5 py-3"><p className="font-medium text-slate-800">{row.product_name}</p><p className="text-xs text-slate-400">{row.sku}</p></td>
                  <td className="px-5 py-3 text-slate-700">{quantity(row.on_hand)} {row.unit}</td>
                  <td className="px-5 py-3 text-slate-700">{quantity(row.average_daily_demand)}</td>
                  <td className="px-5 py-3 text-slate-700">{quantity(row.projected_demand)}</td>
                  <td className="px-5 py-3 text-slate-700">{row.days_of_cover === null ? "—" : `${quantity(row.days_of_cover)} days`}</td>
                  <td className="px-5 py-3">{row.data_status === "INSUFFICIENT_HISTORY" ? <span className="rounded-full bg-slate-100 px-2.5 py-1 text-xs text-slate-600">Insufficient history</span> : row.stockout_within_horizon ? <span className="rounded-full bg-amber-100 px-2.5 py-1 text-xs font-medium text-amber-800">At risk</span> : <span className="rounded-full bg-emerald-100 px-2.5 py-1 text-xs font-medium text-emerald-800">Covered</span>}</td>
                </tr>)}
              </tbody>
            </table>
          </div>}
      </section>

      <section className="rounded-xl border border-blue-100 bg-blue-50/70 p-5">
        <h2 className="text-sm font-semibold text-blue-950">How these forecasts work</h2>
        <p className="mt-2 text-sm leading-6 text-blue-900">These are transparent statistical baselines, not trained machine-learning predictions. Stock demand uses confirmed sales orders and a calendar-day average over the previous 90 days. Revenue uses non-void issued invoices. Seasonality, supplier lead times, promotions, and future market changes are not modeled. Use the results as decision support; no stock or financial action is performed automatically.</p>
        <ul className="mt-3 list-disc space-y-1 pl-5 text-xs text-blue-800">
          {[...(stockQuery.data?.limitations ?? []), ...(salesQuery.data?.limitations ?? [])].slice(0, 4).map((item) => <li key={item}>{item}</li>)}
        </ul>
      </section>
    </div>
  );
}
