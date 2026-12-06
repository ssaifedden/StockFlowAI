import api from "./api";

/**
 * Thin, endpoint-accurate wrappers around the microservice APIs behind the gateway.
 * Response types are generic on purpose: domain serializers remain the source
 * of truth, so callers should supply their own response type after validating
 * the corresponding backend serializer contract.
 */
export type QueryParams = Record<string, string | number | boolean | undefined>;

function query(params?: QueryParams) {
  return Object.fromEntries(Object.entries(params ?? {}).filter(([, value]) => value !== undefined));
}

export const erpApi = {
  auth: {
    users: {
      list: <T>() => api.get<T>("/auth/users/").then((r) => r.data),
      create: <T, B>(body: B) => api.post<T>("/auth/users/create/", body).then((r) => r.data),
      update: <T, B>(id: number, body: B) => api.patch<T>(`/auth/users/${id}/`, body).then((r) => r.data),
    },
    company: {
      get: <T>() => api.get<T>("/auth/company/").then((r) => r.data),
      update: <T, B>(body: B) => api.patch<T>("/auth/company/", body).then((r) => r.data),
    },
  },

  catalog: {
    categories: {
      list: <T>(params?: QueryParams) =>
        api.get<T>("/catalog/categories/", { params: query(params) }).then((r) => r.data),
      get: <T>(id: number) => api.get<T>(`/catalog/categories/${id}/`).then((r) => r.data),
      create: <T, B>(body: B) => api.post<T>("/catalog/categories/", body).then((r) => r.data),
      update: <T, B>(id: number, body: B) => api.patch<T>(`/catalog/categories/${id}/`, body).then((r) => r.data),
      remove: (id: number) => api.delete(`/catalog/categories/${id}/`),
    },
    products: {
      list: <T>(params?: QueryParams) =>
        api.get<T>("/catalog/products/", { params: query(params) }).then((r) => r.data),
      get: <T>(id: number) => api.get<T>(`/catalog/products/${id}/`).then((r) => r.data),
      create: <T, B>(body: B) => api.post<T>("/catalog/products/", body).then((r) => r.data),
      update: <T, B>(id: number, body: B) => api.patch<T>(`/catalog/products/${id}/`, body).then((r) => r.data),
      deactivate: (id: number) => api.delete(`/catalog/products/${id}/`),
    },
  },

  inventory: {
    /** In-app alerts (docs/ALERTS_API.md), needs VIEW_STOCK. */
    alerts: <T>() => api.get<T>("/inventory/alerts/").then((r) => r.data),
    warehouses: {
      list: <T>(params?: QueryParams) =>
        api.get<T>("/inventory/warehouses/", { params: query(params) }).then((r) => r.data),
      get: <T>(id: number) => api.get<T>(`/inventory/warehouses/${id}/`).then((r) => r.data),
      create: <T, B>(body: B) => api.post<T>("/inventory/warehouses/", body).then((r) => r.data),
      update: <T, B>(id: number, body: B) => api.patch<T>(`/inventory/warehouses/${id}/`, body).then((r) => r.data),
      deactivate: (id: number) => api.delete(`/inventory/warehouses/${id}/`),
    },
    balances: {
      list: <T>(params?: QueryParams) =>
        api.get<T>("/inventory/stock-balances/", { params: query(params) }).then((r) => r.data),
      lowStock: <T>(params?: QueryParams) =>
        api.get<T>("/inventory/low-stock/", { params: query(params) }).then((r) => r.data),
    },
    movements: {
      list: <T>(params?: QueryParams) =>
        api.get<T>("/inventory/stock-movements/", { params: query(params) }).then((r) => r.data),
      stockIn: <T, B>(body: B) => api.post<T>("/inventory/stock-in/", body).then((r) => r.data),
      stockOut: <T, B>(body: B) => api.post<T>("/inventory/stock-out/", body).then((r) => r.data),
      adjust: <T, B>(body: B) => api.post<T>("/inventory/stock-adjustment/", body).then((r) => r.data),
      stockOutMany: <T, B>(body: B) => api.post<T>("/inventory/stock-out-many/", body).then((r) => r.data),
    },
    transfers: {
      list: <T>(params?: QueryParams) =>
        api.get<T>("/inventory/transfers/", { params: query(params) }).then((r) => r.data),
      create: <T, B>(body: B) => api.post<T>("/inventory/transfers/", body).then((r) => r.data),
    },
    counts: {
      list: <T>(params?: QueryParams) =>
        api.get<T>("/inventory/stock-counts/", { params: query(params) }).then((r) => r.data),
      create: <T, B>(body: B) => api.post<T>("/inventory/stock-counts/", body).then((r) => r.data),
    },
  },

  crm: {
    customers: {
      list: <T>(params?: QueryParams) => api.get<T>("/crm/customers/", { params: query(params) }).then((r) => r.data),
      get: <T>(id: number) => api.get<T>(`/crm/customers/${id}/`).then((r) => r.data),
      create: <T, B>(body: B) => api.post<T>("/crm/customers/", body).then((r) => r.data),
      update: <T, B>(id: number, body: B) => api.patch<T>(`/crm/customers/${id}/`, body).then((r) => r.data),
      deactivate: (id: number) => api.delete(`/crm/customers/${id}/`),
    },
    suppliers: {
      list: <T>(params?: QueryParams) => api.get<T>("/crm/suppliers/", { params: query(params) }).then((r) => r.data),
      get: <T>(id: number) => api.get<T>(`/crm/suppliers/${id}/`).then((r) => r.data),
      create: <T, B>(body: B) => api.post<T>("/crm/suppliers/", body).then((r) => r.data),
      update: <T, B>(id: number, body: B) => api.patch<T>(`/crm/suppliers/${id}/`, body).then((r) => r.data),
      deactivate: (id: number) => api.delete(`/crm/suppliers/${id}/`),
    },
  },

  sales: {
    /** In-app alerts (docs/ALERTS_API.md), needs VIEW_INVOICES. */
    alerts: <T>() => api.get<T>("/sales/alerts/").then((r) => r.data),
    orders: {
      list: <T>(params?: QueryParams) => api.get<T>("/sales/orders/", { params: query(params) }).then((r) => r.data),
      get: <T>(id: number) => api.get<T>(`/sales/orders/${id}/`).then((r) => r.data),
      create: <T, B>(body: B) => api.post<T>("/sales/orders/", body).then((r) => r.data),
      update: <T, B>(id: number, body: B) => api.patch<T>(`/sales/orders/${id}/`, body).then((r) => r.data),
      confirm: <T>(id: number) => api.post<T>(`/sales/orders/${id}/confirm/`).then((r) => r.data),
      cancel: <T>(id: number) => api.post<T>(`/sales/orders/${id}/cancel/`).then((r) => r.data),
      createInvoice: <T, B>(id: number, body?: B) =>
        api.post<T>(`/sales/orders/${id}/invoice/`, body ?? {}).then((r) => r.data),
    },
    invoices: {
      list: <T>(params?: QueryParams) => api.get<T>("/sales/invoices/", { params: query(params) }).then((r) => r.data),
      createPayment: <T, B>(id: number, body: B) =>
        api.post<T>(`/sales/invoices/${id}/payments/`, body).then((r) => r.data),
      void: <T, B>(id: number, body: B) => api.post<T>(`/sales/invoices/${id}/void/`, body).then((r) => r.data),
      pdf: (id: number) => api.get<Blob>(`/sales/invoices/${id}/pdf/`, { responseType: "blob" }).then((r) => r.data),
    },
  },

  purchases: {
    /** In-app alerts (docs/ALERTS_API.md), needs VIEW_PURCHASES. */
    alerts: <T>() => api.get<T>("/purchases/alerts/").then((r) => r.data),
    supplierInvoiceDrafts: {
      list: <T>() => api.get<T>("/purchases/supplier-invoice-drafts/").then((r) => r.data),
      createFromDocument: <T, B>(body: B) =>
        api.post<T>("/purchases/supplier-invoice-drafts/from-document/", body).then((r) => r.data),
      lines: <T>(draftId: number) =>
        api.get<T>(`/purchases/supplier-invoice-drafts/${draftId}/lines/`).then((r) => r.data),
      addLine: <T, B>(draftId: number, body: B) =>
        api.post<T>(`/purchases/supplier-invoice-drafts/${draftId}/lines/`, body).then((r) => r.data),
      match: <T>(draftId: number) =>
        api.get<T>(`/purchases/supplier-invoice-drafts/${draftId}/match/`).then((r) => r.data),
      approve: <T>(draftId: number) =>
        api.post<T>(`/purchases/supplier-invoice-drafts/${draftId}/approve/`).then((r) => r.data),
      linkOrder: <T, B>(draftId: number, body: B) =>
        api.post<T>(`/purchases/supplier-invoice-drafts/${draftId}/link-order/`, body).then((r) => r.data),
    },
    orders: {
      list: <T>(params?: QueryParams) =>
        api.get<T>("/purchases/orders/", { params: query(params) }).then((r) => r.data),
      get: <T>(id: number) => api.get<T>(`/purchases/orders/${id}/`).then((r) => r.data),
      create: <T, B>(body: B) => api.post<T>("/purchases/orders/", body).then((r) => r.data),
      update: <T, B>(id: number, body: B) => api.patch<T>(`/purchases/orders/${id}/`, body).then((r) => r.data),
      submit: <T>(id: number) => api.post<T>(`/purchases/orders/${id}/submit/`).then((r) => r.data),
      approve: <T>(id: number) => api.post<T>(`/purchases/orders/${id}/approve/`).then((r) => r.data),
      cancel: <T>(id: number) => api.post<T>(`/purchases/orders/${id}/cancel/`).then((r) => r.data),
      receive: <T, B>(id: number, body: B) => api.post<T>(`/purchases/orders/${id}/receive/`, body).then((r) => r.data),
      receipts: <T>(id: number) => api.get<T>(`/purchases/orders/${id}/receive/`).then((r) => r.data),
      listReturns: <T>(id: number) => api.get<T>(`/purchases/orders/${id}/returns/`).then((r) => r.data),
      createReturn: <T, B>(id: number, body: B) =>
        api.post<T>(`/purchases/orders/${id}/returns/`, body).then((r) => r.data),
      approveReturn: <T>(id: number, returnId: number) =>
        api.post<T>(`/purchases/orders/${id}/returns/${returnId}/approve/`).then((r) => r.data),
      cancelReturn: <T>(id: number, returnId: number) =>
        api.post<T>(`/purchases/orders/${id}/returns/${returnId}/cancel/`).then((r) => r.data),
    },
  },

  documents: {
    list: <T>() => api.get<T>("/documents/").then((r) => r.data),
    get: <T>(id: string) => api.get<T>(`/documents/${id}/`).then((r) => r.data),
    upload: <T>(body: FormData) =>
      api.post<T>("/documents/", body, { headers: { "Content-Type": "multipart/form-data" } }).then((r) => r.data),
    archive: <T>(id: string) => api.post<T>(`/documents/${id}/archive/`).then((r) => r.data),
    download: (id: string) => api.get<Blob>(`/documents/${id}/download/`, { responseType: "blob" }).then((r) => r.data),
    process: <T>(id: string) => api.post<T>(`/documents/${id}/process/`).then((r) => r.data),
    latestExtraction: <T>(id: string) => api.get<T>(`/documents/${id}/extractions/latest/`).then((r) => r.data),
    reviewField: <T>(
      documentId: string,
      extractionId: string,
      fieldId: string,
      body: { review_status: "ACCEPTED" | "CORRECTED" | "REJECTED"; reviewed_value?: unknown },
    ) =>
      api
        .post<T>(`/documents/${documentId}/extractions/${extractionId}/fields/${fieldId}/review/`, body)
        .then((r) => r.data),
  },

  ai: {
    replenishment: <T>(params?: QueryParams) =>
      api.get<T>("/ai/replenishment/", { params: query(params) }).then((r) => r.data),
    forecast: <T>(productId: number, params?: QueryParams) =>
      api.get<T>(`/ai/forecast/${productId}/`, { params: query(params) }).then((r) => r.data),
  },

  audit: {
    events: <T>(params?: QueryParams) => api.get<T>("/audit/events/", { params: query(params) }).then((r) => r.data),
  },

  reports: {
    dashboard: <T>(params?: QueryParams) =>
      api.get<T>("/reports/dashboard/", { params: query(params) }).then((r) => r.data),
    salesOverview: <T>(params?: QueryParams) =>
      api.get<T>("/reports/sales/overview/", { params: query(params) }).then((r) => r.data),
    salesTrends: <T>(params?: QueryParams) =>
      api.get<T>("/reports/sales/trends/", { params: query(params) }).then((r) => r.data),
    topSellingProducts: <T>(params?: QueryParams) =>
      api.get<T>("/reports/sales/top-products/", { params: query(params) }).then((r) => r.data),
    inventorySummary: <T>(params?: QueryParams) =>
      api.get<T>("/reports/inventory/summary/", { params: query(params) }).then((r) => r.data),
    purchasesSummary: <T>(params?: QueryParams) =>
      api.get<T>("/reports/purchases/summary/", { params: query(params) }).then((r) => r.data),
  },
};

export async function downloadReport(path: "sales" | "inventory" | "purchases", params?: QueryParams): Promise<Blob> {
  const response = await api.get<Blob>(`/reports/exports/${path}.xlsx`, {
    params: query(params),
    responseType: "blob",
  });
  return response.data;
}
