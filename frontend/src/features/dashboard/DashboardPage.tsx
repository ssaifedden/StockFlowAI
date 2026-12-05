import { useQuery } from "@tanstack/react-query";
import { Activity, Boxes, CreditCard, Package, ShoppingCart, Truck, Users } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { Link } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { erpApi } from "../../lib/erpApi";
import { apiErrorMessage } from "../../lib/errors";
import { formatMoney, formatNumber, localDateValue } from "../../lib/format";
import { queryKeys } from "../../lib/queryKeys";

interface DashboardData {
  sales: { invoice_count: number; invoiced: string; collected: string; outstanding: string; currency: string } | null;
  inventory: {
    units_received: string;
    units_issued: string;
    net_adjustment: string;
    transferred_units: string;
    stock_count_variance_net: string;
    tracked_products: number;
  } | null;
  purchases: {
    order_count: number;
    approved_order_count: number;
    cancelled_order_count: number;
    goods_receipt_count: number;
    supplier_return_count: number;
  } | null;
}
interface TrendData {
  results: { period: string; invoice_count: number; invoiced: string; collected: string }[];
}

function greeting(date: Date) {
  const hour = date.getHours();
  if (hour < 12) return "Good morning";
  if (hour < 18) return "Good afternoon";
  return "Good evening";
}

const quickActions: { label: string; to: string; icon: LucideIcon; permission: string }[] = [
  { label: "Add product", to: "/products", icon: Package, permission: "MANAGE_PRODUCTS" },
  { label: "New sales order", to: "/sales", icon: ShoppingCart, permission: "MANAGE_SALES" },
  { label: "Add customer", to: "/customers", icon: Users, permission: "MANAGE_CUSTOMERS" },
  { label: "Receive stock", to: "/purchases", icon: Truck, permission: "RECEIVE_PURCHASES" },
];

export default function DashboardPage() {
  const { user, can } = useAuth();
  const now = new Date();
  const today = new Intl.DateTimeFormat(undefined, {
    weekday: "long",
    month: "long",
    day: "numeric",
    year: "numeric",
  }).format(now);
  const start = new Date(now);
  start.setDate(start.getDate() - 29);
  const range = { date_from: localDateValue(start), date_to: localDateValue(now) };

  const dashboardQuery = useQuery({
    queryKey: queryKeys.reports.dashboard(range),
    queryFn: () => erpApi.reports.dashboard<DashboardData>(range),
    enabled: can("VIEW_REPORTS"),
  });
  const trendQuery = useQuery({
    queryKey: queryKeys.reports.salesTrends({ ...range, period: "day" }),
    queryFn: () => erpApi.reports.salesTrends<TrendData>({ ...range, period: "day" }),
    enabled: can("VIEW_REPORTS"),
  });

  const data = dashboardQuery.data;
  const trend = trendQuery.data?.results ?? [];
  const maxRevenue = Math.max(1, ...trend.map((row) => Number(row.invoiced)));
  const loading = dashboardQuery.isLoading;
  const firstName = user?.full_name?.trim().split(/\s+/)[0];

  const cards = [
    {
      label: "Invoiced revenue · 30 days",
      value: data?.sales ? formatMoney(data.sales.invoiced) : "—",
      detail: data?.sales ? `${data.sales.invoice_count} invoices issued` : "No sales data",
      icon: CreditCard,
    },
    {
      label: "Payments collected",
      value: data?.sales ? formatMoney(data.sales.collected) : "—",
      detail: data?.sales ? `${formatMoney(data.sales.outstanding)} outstanding` : "No sales data",
      icon: ShoppingCart,
    },
    {
      label: "Stock units received",
      value: data?.inventory ? formatNumber(data.inventory.units_received) : "—",
      detail: data?.inventory ? `${data.inventory.tracked_products} products moved` : "No inventory data",
      icon: Package,
    },
    {
      label: "Stock units issued",
      value: data?.inventory ? formatNumber(data.inventory.units_issued) : "—",
      detail: "Movements in the period",
      icon: Activity,
    },
  ];

  const snapshot: [string, string | number | null][] = [
    ["Purchase orders", data?.purchases?.order_count ?? null],
    ["Approved purchase orders", data?.purchases?.approved_order_count ?? null],
    ["Goods receipts", data?.purchases?.goods_receipt_count ?? null],
    ["Supplier returns", data?.purchases?.supplier_return_count ?? null],
    ["Stock adjustments · net", data?.inventory?.net_adjustment ?? null],
    ["Transferred units", data?.inventory?.transferred_units ?? null],
  ];

  return (
    <div className="space-y-7">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
        <div>
          <p className="text-sm font-medium text-slate-500">{today}</p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-slate-950">
            {greeting(now)}
            {firstName ? `, ${firstName}` : ""}
          </h1>
          <p className="mt-1 text-sm text-slate-500">Your business snapshot for the last 30 days.</p>
        </div>
        {can("VIEW_REPORTS") && (
          <button
            type="button"
            onClick={() => {
              void dashboardQuery.refetch();
              void trendQuery.refetch();
            }}
            disabled={dashboardQuery.isFetching || trendQuery.isFetching}
            className="btn-secondary disabled:cursor-wait disabled:opacity-60"
          >
            {dashboardQuery.isFetching || trendQuery.isFetching ? "Refreshing…" : "Refresh dashboard"}
          </button>
        )}
      </div>

      {!can("VIEW_REPORTS") && (
        <div className="rounded-xl border border-slate-200 bg-white p-4 text-sm text-slate-600">
          Business indicators require the <strong>VIEW_REPORTS</strong> permission. Use the menu to reach your
          workspaces.
        </div>
      )}

      {dashboardQuery.isError && (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800"
        >
          <span>{apiErrorMessage(dashboardQuery.error)}</span>
          <button
            type="button"
            onClick={() => void dashboardQuery.refetch()}
            className="font-semibold underline underline-offset-2"
          >
            Retry
          </button>
        </div>
      )}

      {can("VIEW_REPORTS") && (
        <>
          <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {cards.map(({ label, value, detail, icon: Icon }) => (
              <article className="card p-5" key={label}>
                <div className="flex items-center justify-between">
                  <span className="text-sm font-medium text-slate-500">{label}</span>
                  <span className="rounded-xl bg-brand-50 p-2.5 text-brand-600">
                    <Icon size={18} />
                  </span>
                </div>
                <div className="mt-5">
                  <strong className="text-2xl font-semibold tracking-tight text-slate-950">
                    {loading ? "…" : value}
                  </strong>
                  <p className="mt-1 text-xs text-slate-400">{detail}</p>
                </div>
              </article>
            ))}
          </section>

          <section className="grid gap-5 xl:grid-cols-[1.6fr_1fr]">
            <article className="card p-5 sm:p-6">
              <h2 className="font-semibold text-slate-900">Revenue trend</h2>
              <p className="mt-1 text-sm text-slate-500">Daily invoiced totals · last 30 days</p>
              {trendQuery.isLoading ? (
                <div className="flex h-56 items-center justify-center text-sm text-slate-500">
                  Loading revenue trend…
                </div>
              ) : trend.length === 0 ? (
                <div className="flex h-56 items-center justify-center text-sm text-slate-500">
                  No invoice activity in this period yet.
                </div>
              ) : (
                <div className="mt-7 flex h-56 items-end gap-1 border-b border-s border-slate-100 px-2 pt-4">
                  {trend.map((row) => (
                    <div
                      key={row.period}
                      title={`${row.period}: ${formatMoney(row.invoiced)}`}
                      className="group flex h-full flex-1 items-end"
                    >
                      <div
                        className="w-full rounded-t-sm bg-brand-200 transition-colors group-hover:bg-brand-600"
                        style={{ height: `${Math.max(2, (Number(row.invoiced) / maxRevenue) * 100)}%` }}
                      />
                    </div>
                  ))}
                </div>
              )}
              {trendQuery.isError && (
                <div role="alert" className="mt-3 flex items-center justify-between gap-3 text-sm text-rose-600">
                  <span>Revenue trend unavailable.</span>
                  <button
                    type="button"
                    onClick={() => void trendQuery.refetch()}
                    className="font-semibold underline underline-offset-2"
                  >
                    Retry
                  </button>
                </div>
              )}
            </article>
            <article className="card p-5 sm:p-6">
              <h2 className="font-semibold text-slate-900">Operational snapshot</h2>
              <p className="mt-1 text-sm text-slate-500">Procurement and inventory activity.</p>
              <div className="mt-5 space-y-4">
                {snapshot.map(([label, value]) => (
                  <div
                    key={label}
                    className="flex items-center justify-between border-b border-slate-100 pb-3 last:border-0"
                  >
                    <span className="text-sm text-slate-600">{label}</span>
                    <strong className="text-lg text-slate-900">{loading ? "…" : value === null ? "—" : value}</strong>
                  </div>
                ))}
              </div>
            </article>
          </section>
        </>
      )}

      <section className="card p-5 sm:p-6">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="font-semibold text-slate-900">Quick actions</h2>
            <p className="mt-1 text-sm text-slate-500">Jump directly to common workflows.</p>
          </div>
          <Boxes size={19} className="text-slate-400" />
        </div>
        <div className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-4">
          {quickActions
            .filter((action) => can(action.permission))
            .map(({ label, to, icon: Icon }) => (
              <Link
                key={to}
                to={to}
                className="rounded-xl border border-slate-200 p-4 text-start transition hover:border-brand-200 hover:bg-brand-50/50"
              >
                <Icon size={19} className="text-brand-600" />
                <span className="mt-3 block text-sm font-medium text-slate-700">{label}</span>
              </Link>
            ))}
        </div>
      </section>

      <p className="text-xs text-slate-400">
        Figures come from the Reporting service, which is built from business events and may lag a few seconds behind.
        Current stock balances are on the Inventory page.
      </p>
    </div>
  );
}
