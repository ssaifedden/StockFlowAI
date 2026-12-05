/**
 * English source strings. Every other language must provide the same keys
 * (TypeScript enforces it in fr.ts, ar.ts and zh.ts).
 * Placeholders use {name} and are filled by t(key, { name: value }).
 */
export const en = {
  // Navigation and layout
  "nav.overview": "Overview",
  "nav.products": "Products",
  "nav.inventory": "Inventory",
  "nav.stockOperations": "Stock operations",
  "nav.warehouses": "Warehouses",
  "nav.customers": "Customers",
  "nav.suppliers": "Suppliers",
  "nav.sales": "Sales",
  "nav.payments": "Invoices & Payments",
  "nav.purchases": "Purchases",
  "nav.supplierReturns": "Supplier returns",
  "nav.documents": "Documents",
  "nav.reports": "Reports",
  "nav.audit": "Audit trail",
  "nav.settings": "Settings",
  "nav.help": "Help center",
  "layout.workspace": "Workspace",
  "layout.businessWorkspace": "BUSINESS WORKSPACE",
  "layout.myWorkspace": "My workspace",
  "layout.businessOverview": "Business overview",
  "layout.signOut": "Sign out",
  "layout.mobileNav": "Mobile workspace navigation",
  "layout.loading": "Loading workspace…",
  "layout.workspaceUser": "Workspace user",
  "layout.errorTitle": "This page could not be displayed",
  "layout.errorText": "An unexpected error occurred. Reload the workspace to try again.",
  "layout.reload": "Reload workspace",

  // Common
  "common.refresh": "Refresh",
  "common.refreshing": "Refreshing…",
  "common.retry": "Retry",
  "common.previous": "Previous page",
  "common.next": "Next page",
  "common.noResults": "No results",
  "common.showing": "Showing {from}–{to}",

  // Language
  "language.label": "Language",

  // Authentication
  "auth.welcome": "Welcome back",
  "auth.subtitle": "Sign in to continue to your workspace.",
  "auth.email": "Email address",
  "auth.password": "Password",
  "auth.passwordPlaceholder": "Enter your password",
  "auth.showPassword": "Show password",
  "auth.hidePassword": "Hide password",
  "auth.signIn": "Sign in",
  "auth.signingIn": "Signing in…",
  "auth.failed": "Unable to sign in. Check your details and try again.",
  "auth.secure": "Secure access to your company workspace",
  "auth.checking": "Checking your session…",

  // Permission guard
  "guard.title": "You do not have access to this page",
  "guard.text": "It requires the {permission} permission. Ask your administrator if you need it.",
  "guard.back": "Back to overview",

  // Dashboard
  "dashboard.morning": "Good morning",
  "dashboard.afternoon": "Good afternoon",
  "dashboard.evening": "Good evening",
  "dashboard.subtitle": "Your business snapshot for the last 30 days.",
  "dashboard.refresh": "Refresh dashboard",
  "dashboard.noReports":
    "Business indicators require the {permission} permission. Use the menu to reach your workspaces.",
  "dashboard.invoiced": "Invoiced revenue · 30 days",
  "dashboard.invoicesIssued": "{count} invoices issued",
  "dashboard.collected": "Payments collected",
  "dashboard.outstanding": "{amount} outstanding",
  "dashboard.received": "Stock units received",
  "dashboard.productsMoved": "{count} products moved",
  "dashboard.issued": "Stock units issued",
  "dashboard.movementsInPeriod": "Movements in the period",
  "dashboard.noSales": "No sales data",
  "dashboard.noInventory": "No inventory data",
  "dashboard.trend": "Revenue trend",
  "dashboard.trendSubtitle": "Invoiced and collected per day · last 30 days",
  "dashboard.trendLoading": "Loading revenue trend…",
  "dashboard.trendEmpty": "No invoice activity in this period yet.",
  "dashboard.trendError": "Revenue trend unavailable.",
  "dashboard.seriesInvoiced": "Invoiced",
  "dashboard.seriesCollected": "Collected",
  "dashboard.snapshot": "Operational snapshot",
  "dashboard.snapshotSubtitle": "Procurement and inventory activity.",
  "dashboard.purchaseOrders": "Purchase orders",
  "dashboard.approvedPurchaseOrders": "Approved purchase orders",
  "dashboard.goodsReceipts": "Goods receipts",
  "dashboard.supplierReturns": "Supplier returns",
  "dashboard.netAdjustment": "Stock adjustments · net",
  "dashboard.transferred": "Transferred units",
  "dashboard.quickActions": "Quick actions",
  "dashboard.quickActionsSubtitle": "Jump directly to common workflows.",
  "dashboard.addProduct": "Add product",
  "dashboard.newSalesOrder": "New sales order",
  "dashboard.addCustomer": "Add customer",
  "dashboard.receiveStock": "Receive stock",
  "dashboard.footnote":
    "Figures come from the Reporting service, which is built from business events and may lag a few seconds behind. Current stock balances are on the Inventory page.",

  // Audit trail
  "audit.kicker": "Security",
  "audit.title": "Audit trail",
  "audit.subtitle": "Every create, update and delete made by your company's users, across all services.",
  "audit.service": "Service",
  "audit.allServices": "All services",
  "audit.operation": "Operation",
  "audit.allOperations": "All operations",
  "audit.actionContains": "Action contains",
  "audit.actionPlaceholder": "e.g. invoices",
  "audit.from": "From",
  "audit.to": "To",
  "audit.loading": "Loading audit events…",
  "audit.empty": "No audit events",
  "audit.emptyText": "Nothing matches these filters yet.",
  "audit.when": "When",
  "audit.user": "User",
  "audit.path": "Path",
  "audit.result": "Result",
  "audit.unknownUser": "User #{id}",
  "audit.requestId": "Request id (also in gateway logs)",

  // Settings
  "settings.title": "Settings",
  "settings.preferences": "Preferences",
  "settings.languageText": "Choose the language of the workspace. Arabic switches the layout to right-to-left.",
  "settings.regional": "Regional format",
  "settings.regionalText": "Currency: MAD · Numbers and dates follow the selected language.",

  // Help
  "help.title": "Help center",
  "help.intro": "Get help using StockFlowAI.",
  "help.quickStart": "Quick start",
  "help.quickStartText":
    "Start by adding products, warehouses, customers and suppliers. Then create sales or purchase orders to track your operations.",
  "help.support": "Support",
  "help.supportText":
    "If something is not working, note the page, the action and the error message so your administrator can investigate.",

  // API errors
  "error.generic": "Something went wrong. Please try again.",
  "error.timeout": "The server took too long to respond. Please try again.",
  "error.network": "Cannot reach the StockFlowAI API gateway. Check that the services are running.",
  "error.401": "Your session has expired. Sign in again.",
  "error.403": "Your account does not have permission for this action.",
  "error.404": "The requested record was not found.",
  "error.unavailable": "A StockFlowAI service is temporarily unavailable. Please retry in a moment.",
  "error.http": "{message} (HTTP {status})",
} as const;

export type MessageKey = keyof typeof en;
export type Messages = Record<MessageKey, string>;
