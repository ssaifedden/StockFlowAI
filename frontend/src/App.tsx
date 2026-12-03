import {
  Activity,
  ArrowDownRight,
  ArrowUpRight,
  Bell,
  Boxes,
  ChevronDown,
  CircleHelp,
  Command,
  CreditCard,
  LayoutDashboard,
  LogOut,
  Package,
  Search,
  Settings2,
  ShoppingBag,
  ShoppingCart,
  Users,
  Truck,
  Warehouse,
} from "lucide-react";
import { Navigate, NavLink, Route, Routes } from "react-router-dom";
import { useAuth } from "./features/auth/AuthContext";
import LoginPage from "./features/auth/LoginPage";
import ProtectedRoute from "./features/auth/ProtectedRoute";
import ProductsPage from "./features/catalog/ProductsPage";
import InventoryPage from "./features/inventory/InventoryPage";
import WarehousesPage from "./features/inventory/WarehousesPage";
import ContactsPage from "./features/crm/ContactsPage";
import SalesPage from "./features/sales/SalesPage";
import InvoicesPage from "./features/sales/InvoicesPage";
import PurchasesPage from "./features/purchases/PurchasesPage";

const navigation = [
  { label: "Overview", to: "/", icon: LayoutDashboard },
  { label: "Products", to: "/products", icon: Package },
  { label: "Inventory", to: "/inventory", icon: Boxes },
  { label: "Warehouses", to: "/warehouses", icon: Warehouse },
  { label: "Customers", to: "/customers", icon: Users },
  { label: "Suppliers", to: "/suppliers", icon: Truck },
  { label: "Sales", to: "/sales", icon: ShoppingCart },
  { label: "Purchases", to: "/purchases", icon: ShoppingBag },
  { label: "Payments", to: "/payments", icon: CreditCard },
];

const metrics = [
  { label: "Total revenue", value: "MAD 284,560", change: "+12.8%", positive: true, icon: CreditCard },
  { label: "Total orders", value: "1,284", change: "+8.2%", positive: true, icon: ShoppingCart },
  { label: "Active products", value: "856", change: "+4.6%", positive: true, icon: Package },
  { label: "Low stock items", value: "23", change: "-2.4%", positive: false, icon: Activity },
];

function Overview() {
  const today = new Intl.DateTimeFormat(undefined, {
    weekday: "long",
    month: "long",
    day: "numeric",
    year: "numeric",
  }).format(new Date());

  return (
    <div className="space-y-7">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
        <div>
          <p className="text-sm font-medium text-slate-500">{today}</p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-slate-950">Good morning 👋</h1>
          <p className="mt-1 text-sm text-slate-500">Here&apos;s what&apos;s happening with your business today.</p>
        </div>
        <button className="btn-primary">Download report</button>
      </div>

      <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {metrics.map((metric) => {
          const Icon = metric.icon;
          return (
            <article className="card p-5" key={metric.label}>
              <div className="flex items-center justify-between">
                <span className="text-sm font-medium text-slate-500">{metric.label}</span>
                <span className="rounded-xl bg-brand-50 p-2.5 text-brand-600"><Icon size={18} /></span>
              </div>
              <div className="mt-5 flex items-end justify-between gap-2">
                <strong className="text-2xl font-semibold tracking-tight text-slate-950">{metric.value}</strong>
                <span className={`inline-flex items-center gap-1 text-xs font-semibold ${metric.positive ? "text-emerald-600" : "text-amber-600"}`}>
                  {metric.positive ? <ArrowUpRight size={14} /> : <ArrowDownRight size={14} />}
                  {metric.change}
                </span>
              </div>
              <p className="mt-1 text-xs text-slate-400">Compared to last month</p>
            </article>
          );
        })}
      </section>

      <section className="grid gap-5 xl:grid-cols-[1.6fr_1fr]">
        <article className="card p-5 sm:p-6">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="font-semibold text-slate-900">Revenue overview</h2>
              <p className="mt-1 text-sm text-slate-500">Your sales performance over time</p>
            </div>
            <button className="btn-secondary">Last 7 days <ChevronDown size={14} /></button>
          </div>
          <div className="mt-8 flex h-56 items-end gap-3 border-b border-l border-slate-100 px-3 pb-0 pt-4">
            {[38, 54, 44, 68, 57, 78, 63, 88, 72, 94, 76, 100].map((height, index) => (
              <div className="group flex h-full flex-1 items-end" key={index}>
                <div className="w-full rounded-t-md bg-brand-100 transition-colors group-hover:bg-brand-500" style={{ height: `${height}%` }} />
              </div>
            ))}
          </div>
          <div className="mt-3 flex justify-between pl-2 text-xs text-slate-400">
            <span>Mon</span><span>Tue</span><span>Wed</span><span>Thu</span><span>Fri</span><span>Sat</span><span>Sun</span>
          </div>
        </article>

        <article className="card p-5 sm:p-6">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="font-semibold text-slate-900">Quick actions</h2>
              <p className="mt-1 text-sm text-slate-500">Common tasks, one click away</p>
            </div>
            <Command size={18} className="text-slate-400" />
          </div>
          <div className="mt-5 grid grid-cols-2 gap-3">
            {[
              ["Add product", Package],
              ["New sale", ShoppingCart],
              ["Add customer", Users],
              ["Stock in", Boxes],
            ].map(([label, Icon]) => {
              const ActionIcon = Icon as typeof Package;
              return (
                <button className="rounded-xl border border-slate-200 p-4 text-left transition hover:border-brand-200 hover:bg-brand-50/50" key={label as string}>
                  <ActionIcon size={19} className="text-brand-600" />
                  <span className="mt-3 block text-sm font-medium text-slate-700">{label as string}</span>
                </button>
              );
            })}
          </div>
        </article>
      </section>

      <section className="card overflow-hidden">
        <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
          <div>
            <h2 className="font-semibold text-slate-900">Recent activity</h2>
            <p className="mt-1 text-sm text-slate-500">Latest updates across your workspace</p>
          </div>
          <button className="text-sm font-medium text-brand-600 hover:text-brand-700">View all</button>
        </div>
        <div className="divide-y divide-slate-100">
          {[
            ["New order created", "Order #SO-2026-1284 · 12 minutes ago", "MAD 4,850", "bg-emerald-50 text-emerald-600"],
            ["Stock level updated", "Warehouse Central · 38 minutes ago", "24 units", "bg-blue-50 text-blue-600"],
            ["Invoice payment received", "Invoice #INV-2026-0932 · 1 hour ago", "MAD 2,300", "bg-violet-50 text-violet-600"],
          ].map(([title, detail, amount, tone]) => (
            <div className="flex flex-wrap items-center justify-between gap-3 px-5 py-4" key={title}>
              <div className="flex items-center gap-3">
                <span className={`rounded-xl p-2.5 ${tone}`}><Activity size={17} /></span>
                <div><p className="text-sm font-medium text-slate-800">{title}</p><p className="mt-1 text-xs text-slate-400">{detail}</p></div>
              </div>
              <span className="text-sm font-semibold text-slate-700">{amount}</span>
            </div>
          ))}
        </div>
      </section>
      <p className="text-xs text-slate-400">Preview data only — live metrics will be connected to the StockFlowAI API in the next integration step.</p>
    </div>
  );
}

function Placeholder({ title }: { title: string }) {
  return (
    <div className="card flex min-h-72 flex-col items-center justify-center p-8 text-center">
      <div className="rounded-2xl bg-brand-50 p-4 text-brand-600"><Boxes size={26} /></div>
      <h1 className="mt-5 text-xl font-semibold text-slate-900">{title}</h1>
      <p className="mt-2 max-w-md text-sm leading-6 text-slate-500">This module is part of the StockFlowAI frontend roadmap. We&apos;ll connect it to the matching Django REST endpoints after the shared app foundation is ready.</p>
      <span className="mt-5 rounded-full bg-amber-50 px-3 py-1 text-xs font-semibold text-amber-700">Coming next</span>
    </div>
  );
}

function DashboardLayout() {
  const { user, signOut } = useAuth();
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
            {navigation.map(({ label, to, icon: Icon }) => (
              <NavLink key={to} to={to} end={to === "/"} className={({ isActive }) => `nav-link ${isActive ? "nav-link-active" : ""}`}>
                <Icon size={18} /><span>{label}</span>
              </NavLink>
            ))}
          </nav>
        </div>
        <div className="mt-auto space-y-1 border-t border-slate-100 p-4">
          <button className="nav-link w-full"><Settings2 size={18} />Settings</button>
          <button className="nav-link w-full"><CircleHelp size={18} />Help center</button>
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
            <label className="hidden items-center gap-2 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 md:flex"><Search size={16} className="text-slate-400" /><input className="w-36 bg-transparent text-sm outline-none placeholder:text-slate-400" placeholder="Search anything..." /></label>
            <button aria-label="Notifications" className="relative rounded-xl p-2 text-slate-500 hover:bg-slate-100"><Bell size={19} /><span className="absolute right-2 top-2 h-2 w-2 rounded-full bg-rose-500 ring-2 ring-white" /></button>
            <button onClick={() => void signOut()} aria-label="Sign out" title="Sign out" className="flex h-9 w-9 items-center justify-center rounded-full bg-slate-900 text-xs font-bold text-white hover:bg-rose-700">{initials || "U"}</button>
          </div>
        </header>
        <main className="mx-auto max-w-[1440px] p-5 sm:p-8">
          <Routes>
            <Route path="/" element={<Overview />} />
            <Route path="/products" element={<ProductsPage />} />
            <Route path="/inventory" element={<InventoryPage />} />
            <Route path="/warehouses" element={<WarehousesPage />} />
            <Route path="/customers" element={<ContactsPage kind="customers" />} />
            <Route path="/suppliers" element={<ContactsPage kind="suppliers" />} />
            <Route path="/sales" element={<SalesPage />} />
            <Route path="/purchases" element={<PurchasesPage />} />
            <Route path="/payments" element={<InvoicesPage />} />\n            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </main>
      </div>
    </div>
  );
}


export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route element={<ProtectedRoute />}>
        <Route path="/*" element={<DashboardLayout />} />
      </Route>
    </Routes>
  );
}
