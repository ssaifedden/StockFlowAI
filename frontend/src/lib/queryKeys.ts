export const queryKeys = {
  auth: {
    session: ["auth", "session"] as const,
    users: ["auth", "users"] as const,
    company: ["auth", "company"] as const,
  },
  catalog: {
    all: ["catalog"] as const,
    products: (filters?: Record<string, unknown>) => ["catalog", "products", filters ?? {}] as const,
    product: (id: number) => ["catalog", "products", id] as const,
    categories: (filters?: Record<string, unknown>) => ["catalog", "categories", filters ?? {}] as const,
    category: (id: number) => ["catalog", "categories", id] as const,
  },
  inventory: {
    all: ["inventory"] as const,
    warehouses: (filters?: Record<string, unknown>) => ["inventory", "warehouses", filters ?? {}] as const,
    warehouse: (id: number) => ["inventory", "warehouses", id] as const,
    balances: (filters?: Record<string, unknown>) => ["inventory", "balances", filters ?? {}] as const,
    movements: (filters?: Record<string, unknown>) => ["inventory", "movements", filters ?? {}] as const,
    lowStock: (filters?: Record<string, unknown>) => ["inventory", "low-stock", filters ?? {}] as const,
    transfers: (filters?: Record<string, unknown>) => ["inventory", "transfers", filters ?? {}] as const,
    counts: (filters?: Record<string, unknown>) => ["inventory", "counts", filters ?? {}] as const,
  },
  crm: {
    all: ["crm"] as const,
    customers: (filters?: Record<string, unknown>) => ["crm", "customers", filters ?? {}] as const,
    customer: (id: number) => ["crm", "customers", id] as const,
    suppliers: (filters?: Record<string, unknown>) => ["crm", "suppliers", filters ?? {}] as const,
    supplier: (id: number) => ["crm", "suppliers", id] as const,
  },
  sales: {
    all: ["sales"] as const,
    orders: (filters?: Record<string, unknown>) => ["sales", "orders", filters ?? {}] as const,
    order: (id: number) => ["sales", "orders", id] as const,
    invoices: (filters?: Record<string, unknown>) => ["sales", "invoices", filters ?? {}] as const,
  },
  purchases: {
    all: ["purchases"] as const,
    supplierInvoiceDrafts: ["purchases", "supplier-invoice-drafts"] as const,
    orders: (filters?: Record<string, unknown>) => ["purchases", "orders", filters ?? {}] as const,
    order: (id: number) => ["purchases", "orders", id] as const,
    receipts: (orderId: number) => ["purchases", "receipts", orderId] as const,
    supplierReturns: (orderId?: number) =>
      ["purchases", "supplier-returns", ...(orderId === undefined ? [] : [orderId])] as const,
  },
  documents: {
    all: ["documents"] as const,
    detail: (id: string) => ["documents", id] as const,
    extraction: (id: string) => ["documents", id, "latest-extraction"] as const,
  },
  ai: {
    all: ["ai"] as const,
    replenishment: ["ai", "replenishment"] as const,
    forecast: (productId: number, horizonDays: number) => ["ai", "forecast", productId, horizonDays] as const,
  },
  alerts: {
    all: ["alerts"] as const,
    service: (service: "inventory" | "sales" | "purchases") => ["alerts", service] as const,
  },
  audit: {
    events: (filters?: Record<string, unknown>) => ["audit", "events", filters ?? {}] as const,
  },
  reports: {
    all: ["reports"] as const,
    dashboard: (filters?: Record<string, unknown>) => ["reports", "dashboard", filters ?? {}] as const,
    salesOverview: (filters?: Record<string, unknown>) => ["reports", "sales-overview", filters ?? {}] as const,
    salesTrends: (filters?: Record<string, unknown>) => ["reports", "sales-trends", filters ?? {}] as const,
    topProducts: (filters?: Record<string, unknown>) => ["reports", "top-products", filters ?? {}] as const,
    inventorySummary: ["reports", "inventory-summary"] as const,
    purchasesSummary: (filters?: Record<string, unknown>) => ["reports", "purchases-summary", filters ?? {}] as const,
  },
} as const;
