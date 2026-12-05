import { Component, lazy, Suspense } from "react";
import type { ErrorInfo, ReactNode } from "react";
import {
  Activity,
  Boxes,
  CircleHelp,
  CreditCard,
  FileBarChart,
  LayoutDashboard,
  LogOut,
  Package,
  Settings2,
  ShoppingBag,
  ShoppingCart,
  Users,
  Truck,
  Warehouse,
  RotateCcw,
  FileText,
} from "lucide-react";
import { Link, Navigate, NavLink, Route, Routes } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { erpApi } from "./lib/erpApi";
import { queryKeys } from "./lib/queryKeys";
import { useAuth } from "./features/auth/AuthContext";
import ProtectedRoute from "./features/auth/ProtectedRoute";
import SettingsPage from "./features/settings/SettingsPage";
import HelpPage from "./features/help/HelpPage";
import { LanguageSwitcher, useLanguage } from "./lib/i18n";

const LoginPage = lazy(() => import("./features/auth/LoginPage"));
const ProductsPage = lazy(() => import("./features/catalog/ProductsPage"));
const InventoryPage = lazy(() => import("./features/inventory/InventoryPage"));
const WarehousesPage = lazy(() => import("./features/inventory/WarehousesPage"));
const StockOperationsPage = lazy(() => import("./features/inventory/StockOperationsPage"));
const ContactsPage = lazy(() => import("./features/crm/ContactsPage"));
const SalesPage = lazy(() => import("./features/sales/SalesPage"));
const InvoicesPage = lazy(() => import("./features/sales/InvoicesPage"));
const PurchasesPage = lazy(() => import("./features/purchases/PurchasesPage"));
const ReportsPage = lazy(() => import("./features/reports/ReportsPage"));
const SupplierReturnsPage = lazy(() => import("./features/purchases/SupplierReturnsPage"));
const DocumentsPage = lazy(() => import("./features/documents/DocumentsPage"));


class AppErrorBoundary extends Component<{ children: ReactNode }, { hasError: boolean }> {
  state = { hasError: false };

  static getDerivedStateFromError() {
    return { hasError: true };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("StockFlowAI frontend rendering error:", error, info.componentStack);
  }

  render() {
    if (this.state.hasError) {
      return (
        <main className="flex min-h-screen items-center justify-center bg-slate-50 p-6">
          <section role="alert" className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-8 text-center shadow-sm">
            <h1 className="text-lg font-semibold text-slate-900">This page could not be displayed</h1>
            <p className="mt-2 text-sm text-slate-600">An unexpected frontend error occurred. Reload the workspace to try again.</p>
            <button type="button" onClick={() => window.location.reload()} className="btn-primary mt-6">Reload workspace</button>
          </section>
        </main>
      );
    }
    return this.props.children;
  }
}

function PageLoader() {
  return <div role="status" aria-live="polite" className="flex min-h-[40vh] items-center justify-center text-sm text-slate-500">Loading workspace…</div>;
}

const navigation = [
  { key: "overview", to: "/", icon: LayoutDashboard },
  { key: "products", to: "/products", icon: Package },
  { key: "inventory", to: "/inventory", icon: Boxes },
  { key: "stockOperations", to: "/stock-operations", icon: Activity },
  { key: "warehouses", to: "/warehouses", icon: Warehouse },
  { key: "customers", to: "/customers", icon: Users },
  { key: "suppliers", to: "/suppliers", icon: Truck },
  { key: "sales", to: "/sales", icon: ShoppingCart },
  { key: "purchases", to: "/purchases", icon: ShoppingBag },
  { key: "supplierReturns", to: "/supplier-returns", icon: RotateCcw },
  { key: "documents", to: "/documents", icon: FileText },
  { key: "payments", to: "/payments", icon: CreditCard },
  { key: "reports", to: "/reports", icon: FileBarChart },
];

interface DashboardData {
  sales: { invoice_count: number; invoiced: string; collected: string; outstanding: string; currency: string } | null;
  inventory: { units_received: string; units_issued: string; net_adjustment: string; transferred_units: string; stock_count_variance_net: string; tracked_products: number; projection?: string; note?: string } | null;
  purchases: { order_count: number; approved_order_count: number; cancelled_order_count: number; goods_receipt_count: number; supplier_return_count: number; ordered_totals_by_currency: { currency: string; order_count: number; total: string }[] } | null;
}
interface TrendData { results: { period: string; invoice_count: number; invoiced: string; collected: string }[] }
function money(value:string){return Number(value).toLocaleString(undefined,{style:"currency",currency:"MAD",maximumFractionDigits:2});}
function localDateValue(date:Date){const year=date.getFullYear();const month=String(date.getMonth()+1).padStart(2,"0");const day=String(date.getDate()).padStart(2,"0");return `${year}-${month}-${day}`;}
function dashboardErrorMessage(error:unknown){const response=(error as {response?:{status?:number;data?:{detail?:string;message?:string}}})?.response;const status=response?.status;const detail=response?.data?.detail??response?.data?.message;if(status===401)return "Your session has expired. Sign in again.";if(status===403)return detail??"Your account does not have the VIEW_REPORTS permission.";if(status===502||status===503||status===504)return "The Reporting service is unavailable. Check the microservices stack.";return detail??`Dashboard request failed${status?` (HTTP ${status})`:""}. Retry the request.`;}
function Overview() {
  const today=new Intl.DateTimeFormat(undefined,{weekday:"long",month:"long",day:"numeric",year:"numeric"}).format(new Date());
  const end=new Date();const start=new Date();start.setDate(start.getDate()-29);
  const dateFrom=localDateValue(start);const dateTo=localDateValue(end);
  const dashboardQuery=useQuery({queryKey:queryKeys.reports.dashboard({date_from:dateFrom,date_to:dateTo}),queryFn:()=>erpApi.reports.dashboard<DashboardData>({date_from:dateFrom,date_to:dateTo})});
  const trendQuery=useQuery({queryKey:queryKeys.reports.salesTrends({date_from:dateFrom,date_to:dateTo,period:"day"}),queryFn:()=>erpApi.reports.salesTrends<TrendData>({date_from:dateFrom,date_to:dateTo,period:"day"})});
  const data=dashboardQuery.data;const maxRevenue=Math.max(1,...(trendQuery.data?.results??[]).map(row=>Number(row.invoiced)));
  const cards=[
    {label:"Invoiced revenue · 30 days",value:data?.sales?money(data.sales.invoiced):"—",detail:data?.sales?`${data.sales.invoice_count} invoices issued`:"Sales report permission required",icon:CreditCard},
    {label:"Payments collected",value:data?.sales?money(data.sales.collected):"—",detail:data?.sales?`${money(data.sales.outstanding)} outstanding`:"Sales report permission required",icon:ShoppingCart},
    {label:"Stock units received",value:data?.inventory?Number(data.inventory.units_received).toLocaleString():"—",detail:data?.inventory?`${data.inventory.tracked_products} products in movement history`:"Inventory report permission required",icon:Package},
    {label:"Stock units issued",value:data?.inventory?Number(data.inventory.units_issued).toLocaleString():"—",detail:data?.inventory?"Movement-based reporting · selected period":"Inventory report permission required",icon:Activity},
  ];
  return <div className="space-y-7">
    <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-end"><div><p className="text-sm font-medium text-slate-500">{today}</p><h1 className="mt-1 text-2xl font-semibold tracking-tight text-slate-950">Good morning 👋</h1><p className="mt-1 text-sm text-slate-500">Your live business snapshot for the last 30 days.</p></div><button type="button" onClick={()=>{void dashboardQuery.refetch();void trendQuery.refetch();}} disabled={dashboardQuery.isFetching||trendQuery.isFetching} className="btn-secondary disabled:cursor-wait disabled:opacity-60">{dashboardQuery.isFetching||trendQuery.isFetching?"Refreshing…":"Refresh dashboard"}</button></div>
    {dashboardQuery.isError&&<div role="alert" className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800"><span>{dashboardErrorMessage(dashboardQuery.error)}</span><button type="button" onClick={()=>void dashboardQuery.refetch()} className="font-semibold underline underline-offset-2">Retry dashboard</button></div>}
    <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">{cards.map(({label,value,detail,icon:Icon})=><article className="card p-5" key={label}><div className="flex items-center justify-between"><span className="text-sm font-medium text-slate-500">{label}</span><span className="rounded-xl bg-brand-50 p-2.5 text-brand-600"><Icon size={18}/></span></div><div className="mt-5"><strong className="text-2xl font-semibold tracking-tight text-slate-950">{dashboardQuery.isLoading?"…":value}</strong><p className="mt-1 text-xs text-slate-400">{detail}</p></div></article>)}</section>
    <section className="grid gap-5 xl:grid-cols-[1.6fr_1fr]">
      <article className="card p-5 sm:p-6"><h2 className="font-semibold text-slate-900">Revenue trend</h2><p className="mt-1 text-sm text-slate-500">Daily invoiced totals · last 30 days</p>
        {trendQuery.isLoading?<div className="flex h-56 items-center justify-center text-sm text-slate-500">Loading revenue trend…</div>:(trendQuery.data?.results.length??0)===0?<div className="flex h-56 items-center justify-center text-sm text-slate-500">No invoice activity in this period yet.</div>:<div className="mt-7 flex h-56 items-end gap-1 border-b border-l border-slate-100 px-2 pt-4">{trendQuery.data!.results.map(row=><div key={row.period} title={`${row.period}: ${money(row.invoiced)}`} className="group flex h-full flex-1 items-end"><div className="w-full rounded-t-sm bg-brand-200 transition-colors group-hover:bg-brand-600" style={{height:`${Math.max(2,Number(row.invoiced)/maxRevenue*100)}%`}}/></div>)}</div>}{trendQuery.isError&&<div role="alert" className="mt-3 flex items-center justify-between gap-3 text-sm text-rose-600"><span>Revenue trend unavailable.</span><button type="button" onClick={()=>void trendQuery.refetch()} className="font-semibold underline underline-offset-2">Retry trend</button></div>}
      </article>
      <article className="card p-5 sm:p-6"><h2 className="font-semibold text-slate-900">Operational snapshot</h2><p className="mt-1 text-sm text-slate-500">Live activity from procurement and inventory.</p><div className="mt-5 space-y-4">{[["Purchase orders",data?.purchases?.order_count??null],["Approved purchase orders",data?.purchases?.approved_order_count??null],["Goods receipts",data?.purchases?.goods_receipt_count??null],["Supplier returns",data?.purchases?.supplier_return_count??null],["Stock adjustments · net",data?.inventory?.net_adjustment??null],["Transferred units",data?.inventory?.transferred_units??null]].map(([label,value])=><div key={String(label)} className="flex items-center justify-between border-b border-slate-100 pb-3 last:border-0"><span className="text-sm text-slate-600">{label}</span><strong className="text-lg text-slate-900">{dashboardQuery.isLoading?"…":value===null?"—":value}</strong></div>)}</div><p className="mt-3 text-xs text-slate-400">Metrics are event projections and may be eventually consistent. Current stock balances and stock valuation are not included in the Reporting service.</p></article>
    </section>
    <section className="card p-5 sm:p-6"><div className="flex items-center justify-between"><div><h2 className="font-semibold text-slate-900">Quick actions</h2><p className="mt-1 text-sm text-slate-500">Jump directly to common workflows.</p></div><Boxes size={19} className="text-slate-400"/></div><div className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-4">{[["Add product","/products",Package],["New sales order","/sales",ShoppingCart],["Add customer","/customers",Users],["Receive stock","/purchases",Truck]].map(([label,to,Icon])=>{const ActionIcon=Icon as typeof Package;return <Link key={String(to)} to={String(to)} className="rounded-xl border border-slate-200 p-4 text-left transition hover:border-brand-200 hover:bg-brand-50/50"><ActionIcon size={19} className="text-brand-600"/><span className="mt-3 block text-sm font-medium text-slate-700">{String(label)}</span></Link>;})}</div></section>
    <p className="text-xs text-slate-400">Figures are returned by the authenticated Django reports API. Revenue reflects invoices issued in the selected period; stock units are current balances.</p>
  </div>;
}

function DashboardLayout() {
  const { user, signOut } = useAuth();
  const { t } = useLanguage();
  const displayName = user?.full_name?.trim() || user?.email || "Workspace user";
  const initials = displayName
    .split(/[\s@._-]+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0].toUpperCase())
    .join("");

  return (
    <div className="min-h-screen bg-slate-50 text-slate-800">
      <aside className="fixed inset-y-0 left-0 z-20 hidden w-64 flex-col border-r border-slate-200 bg-white lg:flex">
        <div className="flex h-20 items-center gap-3 border-b border-slate-100 px-6">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-brand-600 text-white"><Boxes size={22} /></div>
          <div><p className="text-base font-bold tracking-tight text-slate-950">StockFlow<span className="text-brand-600">AI</span></p><p className="text-[11px] font-medium text-slate-400">BUSINESS WORKSPACE</p></div>
        </div>
        <div className="px-4 pt-6">
          <p className="px-3 text-[10px] font-bold uppercase tracking-[0.16em] text-slate-400">Workspace</p>
          <nav className="mt-3 space-y-1">
            {navigation.map(({ key, to, icon: Icon }) => (
              <NavLink key={to} to={to} end={to === "/"} className={({ isActive }) => `nav-link ${isActive ? "nav-link-active" : ""}`}>
                <Icon size={18} /><span>{t(key)}</span>
              </NavLink>
            ))}
          </nav>
        </div>
        <div className="mt-auto space-y-1 border-t border-slate-100 p-4">
          <NavLink to="/settings" className={({isActive}) => `nav-link ${isActive ? "nav-link-active" : ""}`}><Settings2 size={18}/>{t("settings")}</NavLink>
          <NavLink to="/help" className={({isActive}) => `nav-link ${isActive ? "nav-link-active" : ""}`}><CircleHelp size={18}/>{t("help")}</NavLink>
          <div className="mt-4 flex items-center gap-3 rounded-xl bg-slate-50 p-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-full bg-brand-100 text-sm font-bold text-brand-700">{initials || "U"}</div>
            <div className="min-w-0 flex-1"><p className="truncate text-sm font-semibold text-slate-800">{displayName}</p><p className="truncate text-xs text-slate-400">{user?.email}</p></div>
            <button onClick={() => void signOut()} aria-label="Sign out" title="Sign out" className="rounded-lg p-2 text-slate-400 transition hover:bg-rose-50 hover:text-rose-600"><LogOut size={17} /></button>
          </div>
        </div>
      </aside>

      <div className="lg:pl-64">
        <header className="sticky top-0 z-10 flex h-20 items-center justify-between border-b border-slate-200 bg-white/90 px-5 backdrop-blur sm:px-8">
          <div className="flex items-center gap-3"><div className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-600 text-white lg:hidden"><Boxes size={19} /></div><div><p className="text-sm font-semibold text-slate-900">My workspace</p><p className="text-xs text-slate-400">Business overview</p></div></div>
          <div className="flex items-center gap-2 sm:gap-4">
            <LanguageSwitcher />
            <button onClick={() => void signOut()} aria-label="Sign out" title="Sign out" className="flex h-9 w-9 items-center justify-center rounded-full bg-slate-900 text-xs font-bold text-white hover:bg-rose-700">{initials || "U"}</button>
          </div>
        </header>
        <nav aria-label="Mobile workspace navigation" className="flex gap-1 overflow-x-auto border-b border-slate-200 bg-white px-3 py-2 lg:hidden">
          {navigation.map(({ key, to, icon: Icon }) => (
            <NavLink key={to} to={to} end={to === "/"} className={({ isActive }) => `inline-flex shrink-0 items-center gap-2 rounded-lg px-3 py-2 text-xs font-medium transition ${isActive ? "bg-brand-50 text-brand-700" : "text-slate-600 hover:bg-slate-50"}`}>
              <Icon size={15} /><span>{t(key)}</span>
            </NavLink>
          ))}
        </nav>
        <main className="mx-auto max-w-[1440px] p-5 sm:p-8">
          <Suspense fallback={<PageLoader />}>
          <Routes>
            <Route path="/" element={<Overview />} />
            <Route path="/products" element={<ProductsPage />} />
            <Route path="/inventory" element={<InventoryPage />} />
            <Route path="/stock-operations" element={<StockOperationsPage />} />
            <Route path="/warehouses" element={<WarehousesPage />} />
            <Route path="/customers" element={<ContactsPage kind="customers" />} />
            <Route path="/suppliers" element={<ContactsPage kind="suppliers" />} />
            <Route path="/sales" element={<SalesPage />} />
            <Route path="/purchases" element={<PurchasesPage />} />
            <Route path="/supplier-returns" element={<SupplierReturnsPage />} />
            <Route path="/documents" element={<DocumentsPage />} />
            <Route path="/payments" element={<InvoicesPage />} />
            <Route path="/reports" element={<ReportsPage />} />
            <Route path="/settings" element={<SettingsPage />} />
            <Route path="/help" element={<HelpPage />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
          </Suspense>
        </main>
      </div>
    </div>
  );
}


export default function App() {
  return (
    <AppErrorBoundary>
      <Suspense fallback={<PageLoader />}>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route element={<ProtectedRoute />}>
          <Route path="/*" element={<DashboardLayout />} />
        </Route>
      </Routes>
      </Suspense>
    </AppErrorBoundary>
  );
}
