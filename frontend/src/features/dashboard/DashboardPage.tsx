import { useQuery } from "@tanstack/react-query";
import { Activity, Boxes, CreditCard, Package, ShoppingCart, Truck, Users } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { Link } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { erpApi } from "../../lib/erpApi";
import { apiErrorMessage } from "../../lib/errors";
import { formatDate, formatMoney, formatNumber, localDateValue } from "../../lib/format";
import { useLanguage } from "../../lib/i18n";
import type { MessageKey } from "../../lib/i18n";
import { queryKeys } from "../../lib/queryKeys";
import RevenueChart, { fillDays } from "./RevenueChart";
import StockRiskCard from "../ai/StockRiskCard";
import AlertsCard from "../alerts/AlertsCard";
import type { TrendRow } from "./RevenueChart";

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
  results: TrendRow[];
}

const WINDOW_DAYS = 30;

function greetingKey(date: Date): MessageKey {
  const hour = date.getHours();
  if (hour < 12) return "dashboard.morning";
  if (hour < 18) return "dashboard.afternoon";
  return "dashboard.evening";
}

const quickActions: { label: MessageKey; to: string; icon: LucideIcon; permission: string }[] = [
  { label: "dashboard.addProduct", to: "/products", icon: Package, permission: "MANAGE_PRODUCTS" },
  { label: "dashboard.newSalesOrder", to: "/sales", icon: ShoppingCart, permission: "MANAGE_SALES" },
  { label: "dashboard.addCustomer", to: "/customers", icon: Users, permission: "MANAGE_CUSTOMERS" },
  { label: "dashboard.receiveStock", to: "/purchases", icon: Truck, permission: "RECEIVE_PURCHASES" },
];

export default function DashboardPage() {
  const { user, can } = useAuth();
  const { t } = useLanguage();
  const canViewReports = can("VIEW_REPORTS");

  const now = new Date();
  const start = new Date(now);
  start.setDate(start.getDate() - (WINDOW_DAYS - 1));
  const range = { date_from: localDateValue(start), date_to: localDateValue(now) };
  const trendParams = { ...range, period: "day" };

  const dashboardQuery = useQuery({
    queryKey: queryKeys.reports.dashboard(range),
    queryFn: () => erpApi.reports.dashboard<DashboardData>(range),
    enabled: canViewReports,
  });
  const trendQuery = useQuery({
    queryKey: queryKeys.reports.salesTrends(trendParams),
    queryFn: () => erpApi.reports.salesTrends<TrendData>(trendParams),
    enabled: canViewReports,
  });

  const data = dashboardQuery.data;
  const loading = dashboardQuery.isLoading;
  const trend = trendQuery.data?.results ?? [];
  const firstName = user?.full_name?.trim().split(/\s+/)[0];
  const refreshing = dashboardQuery.isFetching || trendQuery.isFetching;

  const cards = [
    {
      label: t("dashboard.invoiced"),
      value: data?.sales ? formatMoney(data.sales.invoiced) : "—",
      detail: data?.sales ? t("dashboard.invoicesIssued", { count: data.sales.invoice_count }) : t("dashboard.noSales"),
      icon: CreditCard,
    },
    {
      label: t("dashboard.collected"),
      value: data?.sales ? formatMoney(data.sales.collected) : "—",
      detail: data?.sales
        ? t("dashboard.outstanding", { amount: formatMoney(data.sales.outstanding) })
        : t("dashboard.noSales"),
      icon: ShoppingCart,
    },
    {
      label: t("dashboard.received"),
      value: data?.inventory ? formatNumber(data.inventory.units_received) : "—",
      detail: data?.inventory
        ? t("dashboard.productsMoved", { count: data.inventory.tracked_products })
        : t("dashboard.noInventory"),
      icon: Package,
    },
    {
      label: t("dashboard.issued"),
      value: data?.inventory ? formatNumber(data.inventory.units_issued) : "—",
      detail: t("dashboard.movementsInPeriod"),
      icon: Activity,
    },
  ];

  const snapshot: [string, string | number | null][] = [
    [t("dashboard.purchaseOrders"), data?.purchases?.order_count ?? null],
    [t("dashboard.approvedPurchaseOrders"), data?.purchases?.approved_order_count ?? null],
    [t("dashboard.goodsReceipts"), data?.purchases?.goods_receipt_count ?? null],
    [t("dashboard.supplierReturns"), data?.purchases?.supplier_return_count ?? null],
    [t("dashboard.netAdjustment"), data?.inventory ? formatNumber(data.inventory.net_adjustment) : null],
    [t("dashboard.transferred"), data?.inventory ? formatNumber(data.inventory.transferred_units) : null],
  ];

  return (
    <div className="space-y-7">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
        <div>
          <p className="text-sm font-medium text-slate-500">
            {formatDate(now, { weekday: "long", month: "long", day: "numeric", year: "numeric" })}
          </p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-slate-950">
            {t(greetingKey(now))}
            {firstName ? `, ${firstName}` : ""}
          </h1>
          <p className="mt-1 text-sm text-slate-500">{t("dashboard.subtitle")}</p>
        </div>
        {canViewReports && (
          <button
            type="button"
            onClick={() => {
              void dashboardQuery.refetch();
              void trendQuery.refetch();
            }}
            disabled={refreshing}
            className="btn-secondary disabled:cursor-wait disabled:opacity-60"
          >
            {refreshing ? t("common.refreshing") : t("dashboard.refresh")}
          </button>
        )}
      </div>

      {!canViewReports && (
        <div className="rounded-xl border border-slate-200 bg-white p-4 text-sm text-slate-600">
          {t("dashboard.noReports", { permission: "VIEW_REPORTS" })}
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
            {t("common.retry")}
          </button>
        </div>
      )}

      {canViewReports && (
        <>
          <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {cards.map(({ label, value, detail, icon: Icon }) => (
              <article className="card p-5" key={label}>
                <div className="flex items-center justify-between gap-3">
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
              <h2 className="font-semibold text-slate-900">{t("dashboard.trend")}</h2>
              <p className="mt-1 text-sm text-slate-500">{t("dashboard.trendSubtitle")}</p>
              {trendQuery.isLoading ? (
                <div className="flex h-64 items-center justify-center text-sm text-slate-500">
                  {t("dashboard.trendLoading")}
                </div>
              ) : trendQuery.isError ? (
                <div
                  role="alert"
                  className="flex h-64 flex-col items-center justify-center gap-2 text-sm text-rose-600"
                >
                  <span>{t("dashboard.trendError")}</span>
                  <button
                    type="button"
                    onClick={() => void trendQuery.refetch()}
                    className="font-semibold underline underline-offset-2"
                  >
                    {t("common.retry")}
                  </button>
                </div>
              ) : trend.length === 0 ? (
                <div className="flex h-64 items-center justify-center text-sm text-slate-500">
                  {t("dashboard.trendEmpty")}
                </div>
              ) : (
                <RevenueChart data={fillDays(trend, start, WINDOW_DAYS)} />
              )}
            </article>
            <article className="card p-5 sm:p-6">
              <h2 className="font-semibold text-slate-900">{t("dashboard.snapshot")}</h2>
              <p className="mt-1 text-sm text-slate-500">{t("dashboard.snapshotSubtitle")}</p>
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

      <AlertsCard />

      {can("VIEW_STOCK") && <StockRiskCard />}

      <section className="card p-5 sm:p-6">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="font-semibold text-slate-900">{t("dashboard.quickActions")}</h2>
            <p className="mt-1 text-sm text-slate-500">{t("dashboard.quickActionsSubtitle")}</p>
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
                <span className="mt-3 block text-sm font-medium text-slate-700">{t(label)}</span>
              </Link>
            ))}
        </div>
      </section>

      <p className="text-xs text-slate-400">{t("dashboard.footnote")}</p>
    </div>
  );
}
