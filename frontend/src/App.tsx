import { Component, lazy, Suspense } from "react";
import type { ErrorInfo, ReactNode } from "react";
import {
  Activity,
  Boxes,
  CircleHelp,
  CreditCard,
  FileBarChart,
  FileText,
  LayoutDashboard,
  LogOut,
  Package,
  RotateCcw,
  ScrollText,
  Settings2,
  UserCog,
  ShoppingBag,
  Sparkles,
  ShoppingCart,
  Truck,
  Users,
  Warehouse,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { Navigate, NavLink, Route, Routes } from "react-router-dom";
import { useAuth } from "./features/auth/AuthContext";
import ProtectedRoute from "./features/auth/ProtectedRoute";
import SettingsPage from "./features/settings/SettingsPage";
import HelpPage from "./features/help/HelpPage";
import RequirePermission from "./components/RequirePermission";
import AlertsBell from "./features/alerts/AlertsBell";
import { LanguageSwitcher, translate, useLanguage } from "./lib/i18n";
import type { MessageKey } from "./lib/i18n";

const LoginPage = lazy(() => import("./features/auth/LoginPage"));
const DashboardPage = lazy(() => import("./features/dashboard/DashboardPage"));
const ProductsPage = lazy(() => import("./features/catalog/ProductsPage"));
const InventoryPage = lazy(() => import("./features/inventory/InventoryPage"));
const WarehousesPage = lazy(() => import("./features/inventory/WarehousesPage"));
const StockOperationsPage = lazy(() => import("./features/inventory/StockOperationsPage"));
const ContactsPage = lazy(() => import("./features/crm/ContactsPage"));
const SalesPage = lazy(() => import("./features/sales/SalesPage"));
const InvoicesPage = lazy(() => import("./features/sales/InvoicesPage"));
const PurchasesPage = lazy(() => import("./features/purchases/PurchasesPage"));
const SupplierReturnsPage = lazy(() => import("./features/purchases/SupplierReturnsPage"));
const DocumentsPage = lazy(() => import("./features/documents/DocumentsPage"));
const ReportsPage = lazy(() => import("./features/reports/ReportsPage"));
const AiInsightsPage = lazy(() => import("./features/ai/AiInsightsPage"));
const AuditPage = lazy(() => import("./features/audit/AuditPage"));
const UsersPage = lazy(() => import("./features/users/UsersPage"));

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
          <section
            role="alert"
            className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-8 text-center shadow-sm"
          >
            <h1 className="text-lg font-semibold text-slate-900">{translate("layout.errorTitle")}</h1>
            <p className="mt-2 text-sm text-slate-600">{translate("layout.errorText")}</p>
            <button type="button" onClick={() => window.location.reload()} className="btn-primary mt-6">
              {translate("layout.reload")}
            </button>
          </section>
        </main>
      );
    }
    return this.props.children;
  }
}

function PageLoader() {
  return (
    <div
      role="status"
      aria-live="polite"
      className="flex min-h-[40vh] items-center justify-center text-sm text-slate-500"
    >
      {translate("layout.loading")}
    </div>
  );
}

interface NavItem {
  key: MessageKey;
  to: string;
  icon: LucideIcon;
  /** Permission needed to see the item; the page is guarded with the same code. */
  permission?: string;
  element: ReactNode;
}

/** Single source of truth for menu entries and their routes. */
const navigation: NavItem[] = [
  { key: "nav.overview", to: "/", icon: LayoutDashboard, element: <DashboardPage /> },
  { key: "nav.products", to: "/products", icon: Package, permission: "VIEW_PRODUCTS", element: <ProductsPage /> },
  { key: "nav.inventory", to: "/inventory", icon: Boxes, permission: "VIEW_STOCK", element: <InventoryPage /> },
  {
    key: "nav.stockOperations",
    to: "/stock-operations",
    icon: Activity,
    permission: "VIEW_STOCK",
    element: <StockOperationsPage />,
  },
  { key: "nav.warehouses", to: "/warehouses", icon: Warehouse, permission: "VIEW_STOCK", element: <WarehousesPage /> },
  {
    key: "nav.customers",
    to: "/customers",
    icon: Users,
    permission: "VIEW_CUSTOMERS",
    element: <ContactsPage kind="customers" />,
  },
  {
    key: "nav.suppliers",
    to: "/suppliers",
    icon: Truck,
    permission: "VIEW_SUPPLIERS",
    element: <ContactsPage kind="suppliers" />,
  },
  { key: "nav.sales", to: "/sales", icon: ShoppingCart, permission: "VIEW_SALES", element: <SalesPage /> },
  { key: "nav.payments", to: "/payments", icon: CreditCard, permission: "VIEW_INVOICES", element: <InvoicesPage /> },
  {
    key: "nav.purchases",
    to: "/purchases",
    icon: ShoppingBag,
    permission: "VIEW_PURCHASES",
    element: <PurchasesPage />,
  },
  {
    key: "nav.supplierReturns",
    to: "/supplier-returns",
    icon: RotateCcw,
    permission: "VIEW_PURCHASES",
    element: <SupplierReturnsPage />,
  },
  { key: "nav.documents", to: "/documents", icon: FileText, permission: "VIEW_DOCUMENTS", element: <DocumentsPage /> },
  { key: "nav.reports", to: "/reports", icon: FileBarChart, permission: "VIEW_REPORTS", element: <ReportsPage /> },
  { key: "nav.ai", to: "/ai", icon: Sparkles, permission: "VIEW_STOCK", element: <AiInsightsPage /> },
  { key: "nav.audit", to: "/audit", icon: ScrollText, permission: "VIEW_AUDIT_LOGS", element: <AuditPage /> },
  { key: "nav.users", to: "/users", icon: UserCog, permission: "MANAGE_USERS", element: <UsersPage /> },
];

function initialsOf(name: string) {
  return name
    .split(/[\s@._-]+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0].toUpperCase())
    .join("");
}

function DashboardLayout() {
  const { user, signOut, can } = useAuth();
  const { t } = useLanguage();
  const displayName = user?.full_name?.trim() || user?.email || t("layout.workspaceUser");
  const initials = initialsOf(displayName) || "U";
  const role = user?.roles?.[0];
  const visibleNavigation = navigation.filter((item) => can(item.permission));

  return (
    <div className="min-h-screen bg-slate-50 text-slate-800">
      <aside className="fixed inset-y-0 start-0 z-20 hidden w-64 flex-col border-e border-slate-200 bg-white lg:flex">
        <div className="flex h-20 shrink-0 items-center gap-3 border-b border-slate-100 px-6">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-brand-600 text-white">
            <Boxes size={22} />
          </div>
          <div>
            <p className="text-base font-bold tracking-tight text-slate-950">
              StockFlow<span className="text-brand-600">AI</span>
            </p>
            <p className="text-[11px] font-medium text-slate-400">{t("layout.businessWorkspace")}</p>
          </div>
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto px-4 pt-6">
          <p className="px-3 text-[10px] font-bold uppercase tracking-[0.16em] text-slate-400">
            {t("layout.workspace")}
          </p>
          <nav className="mt-3 space-y-1 pb-4">
            {visibleNavigation.map(({ key, to, icon: Icon }) => (
              <NavLink
                key={to}
                to={to}
                end={to === "/"}
                className={({ isActive }) => `nav-link ${isActive ? "nav-link-active" : ""}`}
              >
                <Icon size={18} />
                <span>{t(key)}</span>
              </NavLink>
            ))}
          </nav>
        </div>
        <div className="shrink-0 space-y-1 border-t border-slate-100 p-4">
          <NavLink to="/settings" className={({ isActive }) => `nav-link ${isActive ? "nav-link-active" : ""}`}>
            <Settings2 size={18} />
            {t("nav.settings")}
          </NavLink>
          <NavLink to="/help" className={({ isActive }) => `nav-link ${isActive ? "nav-link-active" : ""}`}>
            <CircleHelp size={18} />
            {t("nav.help")}
          </NavLink>
          <div className="mt-4 flex items-center gap-3 rounded-xl bg-slate-50 p-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-full bg-brand-100 text-sm font-bold text-brand-700">
              {initials}
            </div>
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-semibold text-slate-800">{displayName}</p>
              <p className="truncate text-xs text-slate-400">{role ? `${role} · ${user?.email}` : user?.email}</p>
            </div>
            <button
              onClick={() => void signOut()}
              aria-label={t("layout.signOut")}
              title={t("layout.signOut")}
              className="rounded-lg p-2 text-slate-400 transition hover:bg-rose-50 hover:text-rose-600"
            >
              <LogOut size={17} />
            </button>
          </div>
        </div>
      </aside>

      <div className="lg:ps-64">
        <header className="sticky top-0 z-10 flex h-20 items-center justify-between border-b border-slate-200 bg-white/90 px-5 backdrop-blur sm:px-8">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-600 text-white lg:hidden">
              <Boxes size={19} />
            </div>
            <div>
              <p className="text-sm font-semibold text-slate-900">{t("layout.myWorkspace")}</p>
              <p className="text-xs text-slate-400">{t("layout.businessOverview")}</p>
            </div>
          </div>
          <div className="flex items-center gap-2 sm:gap-4">
            <LanguageSwitcher />
            <AlertsBell />
            <button
              onClick={() => void signOut()}
              aria-label={t("layout.signOut")}
              title={t("layout.signOut")}
              className="flex h-9 w-9 items-center justify-center rounded-full bg-slate-900 text-xs font-bold text-white hover:bg-rose-700"
            >
              {initials}
            </button>
          </div>
        </header>
        <nav
          aria-label={t("layout.mobileNav")}
          className="flex gap-1 overflow-x-auto border-b border-slate-200 bg-white px-3 py-2 lg:hidden"
        >
          {visibleNavigation.map(({ key, to, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === "/"}
              className={({ isActive }) =>
                `inline-flex shrink-0 items-center gap-2 rounded-lg px-3 py-2 text-xs font-medium transition ${
                  isActive ? "bg-brand-50 text-brand-700" : "text-slate-600 hover:bg-slate-50"
                }`
              }
            >
              <Icon size={15} />
              <span>{t(key)}</span>
            </NavLink>
          ))}
        </nav>
        <main className="mx-auto max-w-[1440px] p-5 sm:p-8">
          <Suspense fallback={<PageLoader />}>
            <Routes>
              {navigation.map(({ to, permission, element }) => (
                <Route
                  key={to}
                  path={to}
                  element={<RequirePermission permission={permission}>{element}</RequirePermission>}
                />
              ))}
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
