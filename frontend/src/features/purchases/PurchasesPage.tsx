import { useMemo, useState } from "react";
import type { FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, PackageCheck, Plus, Search, X } from "lucide-react";
import { erpApi } from "../../lib/erpApi";
import { queryKeys } from "../../lib/queryKeys";
import { apiErrorMessage as errorMessage } from "../../lib/errors";
import { formatMoney, formatNumber, formatSignedDifference } from "../../lib/format";
import { useConfirm } from "../../components/ConfirmDialog";
import StatusBadge from "../../components/StatusBadge";
import { useLanguage } from "../../lib/i18n";
import type { MessageKey } from "../../lib/i18n";

interface Supplier {
  id: number;
  name: string;
  is_active: boolean;
}
interface Product {
  id: number;
  name: string;
  sku: string;
  purchase_price: string;
  is_active: boolean;
}
interface Warehouse {
  id: number;
  name: string;
  is_active: boolean;
}
interface PurchaseLine {
  id: number;
  product_id: number;
  product_name: string;
  sku: string;
  quantity: string;
  received_quantity: string;
  unit_cost: string;
  subtotal: string;
}
interface SupplierInvoiceDraft {
  id: number;
  supplier_id: number;
  purchase_order: number | null;
  invoice_number: string;
  invoice_date: string;
  currency: string;
  total: string;
  status: string;
  source_document_id: string;
  created_at: string;
}
interface InvoiceLine {
  id: number;
  line_number: number;
  description: string;
  product_id: number | null;
  purchase_order_item_id: number | null;
  quantity: string;
  unit_price: string;
  tax_rate: string;
  tax_amount: string;
  line_total: string;
}
interface InvoiceMatchLine {
  invoice_line_id: number;
  purchase_order_item_id?: number;
  ordered_quantity?: string;
  received_quantity?: string;
  invoiced_quantity?: string;
  total_invoiced_quantity_for_po_line?: string;
  ordered_unit_price?: string;
  invoiced_unit_price?: string;
  ordered_tax_rate?: string;
  invoiced_tax_rate?: string;
  quantity_match?: boolean;
  price_match?: boolean;
  tax_match?: boolean;
  status: string;
  reason?: string;
}
interface InvoiceMatch {
  draft_id: number;
  purchase_order_id: number;
  status: string;
  header_total: string;
  lines_total: string;
  header_total_match: boolean;
  lines: InvoiceMatchLine[];
  approval_allowed: boolean;
  side_effects: string;
}
type InvoiceLineForm = {
  line_number: string;
  description: string;
  product_id: string;
  purchase_order_item_id: string;
  quantity: string;
  unit_price: string;
  tax_rate: string;
};
interface PurchaseOrder {
  id: number;
  supplier_id: number;
  order_number: string;
  status: string;
  order_date: string;
  expected_delivery_date: string | null;
  currency: string;
  subtotal: string;
  discount: string;
  tax_total: string;
  total: string;
  notes: string;
  items: PurchaseLine[];
  created_at: string;
}
type LineForm = { product_id: string; quantity: string; unit_cost: string };
const blankLine: LineForm = { product_id: "", quantity: "1", unit_cost: "0.00" };
function localDate(date: Date) {
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, "0");
  const d = String(date.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}
function localDateStamp(date: Date) {
  return localDate(date).replaceAll("-", "");
}

export default function PurchasesPage() {
  const { t } = useLanguage();
  const confirm = useConfirm();
  const client = useQueryClient();
  const labelFor = (prefix: string, value: string) => {
    const key = `${prefix}.${value}`;
    const label = t(key as MessageKey);
    return label === key ? value.replaceAll("_", " ") : label;
  };
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [isOpen, setIsOpen] = useState(false);
  const [supplierId, setSupplierId] = useState("");
  const [orderNumber, setOrderNumber] = useState("");
  const [orderDate, setOrderDate] = useState(localDate(new Date()));
  const [expectedDate, setExpectedDate] = useState("");
  const [discount, setDiscount] = useState("0.00");
  const [notes, setNotes] = useState("");
  const [lines, setLines] = useState<LineForm[]>([{ ...blankLine }]);
  const [formError, setFormError] = useState("");
  const [selectedInvoiceId, setSelectedInvoiceId] = useState<number | null>(null);
  const [invoiceLineForm, setInvoiceLineForm] = useState<InvoiceLineForm>({
    line_number: "1",
    description: "",
    product_id: "",
    purchase_order_item_id: "",
    quantity: "1",
    unit_price: "0.00",
    tax_rate: "0.00",
  });
  const [invoiceLineError, setInvoiceLineError] = useState("");
  const [receivingOrder, setReceivingOrder] = useState<PurchaseOrder | null>(null);
  const [warehouseId, setWarehouseId] = useState("");
  const [receiveQuantities, setReceiveQuantities] = useState<Record<number, string>>({});
  const [receiveError, setReceiveError] = useState("");
  const [receiptKey, setReceiptKey] = useState("");
  const ordersQuery = useQuery({
    queryKey: queryKeys.purchases.orders({ status: statusFilter }),
    queryFn: () =>
      erpApi.purchases.orders.list<PurchaseOrder[]>({ status: statusFilter === "all" ? undefined : statusFilter }),
  });
  const invoiceDraftsQuery = useQuery({
    queryKey: queryKeys.purchases.supplierInvoiceDrafts,
    queryFn: () => erpApi.purchases.supplierInvoiceDrafts.list<SupplierInvoiceDraft[]>(),
  });
  const eligibleOrdersQuery = useQuery({
    queryKey: [...queryKeys.purchases.orders({}), "invoice-link-options"],
    queryFn: () => erpApi.purchases.orders.list<PurchaseOrder[]>({ page_size: 200 }),
  });
  const [invoiceOrderId, setInvoiceOrderId] = useState("");
  const linkInvoiceOrderMutation = useMutation({
    mutationFn: () =>
      erpApi.purchases.supplierInvoiceDrafts.linkOrder<SupplierInvoiceDraft, { purchase_order_id: number }>(
        selectedInvoiceId!,
        { purchase_order_id: Number(invoiceOrderId) },
      ),
    onSuccess: async () => {
      setInvoiceOrderId("");
      await Promise.all([invoiceDraftsQuery.refetch(), invoiceMatchQuery.refetch()]);
    },
  });

  const selectedInvoice = invoiceDraftsQuery.data?.find((d) => d.id === selectedInvoiceId) ?? null;
  const invoiceLinesQuery = useQuery({
    queryKey: [...queryKeys.purchases.supplierInvoiceDrafts, selectedInvoiceId, "lines"],
    queryFn: () => erpApi.purchases.supplierInvoiceDrafts.lines<InvoiceLine[]>(selectedInvoiceId!),
    enabled: selectedInvoiceId !== null,
  });
  const invoiceMatchQuery = useQuery({
    queryKey: [...queryKeys.purchases.supplierInvoiceDrafts, selectedInvoiceId, "match"],
    queryFn: () => erpApi.purchases.supplierInvoiceDrafts.match<InvoiceMatch>(selectedInvoiceId!),
    enabled: selectedInvoiceId !== null && !!selectedInvoice?.purchase_order,
  });
  const addInvoiceLineMutation = useMutation({
    mutationFn: () =>
      erpApi.purchases.supplierInvoiceDrafts.addLine<InvoiceLine, Record<string, unknown>>(selectedInvoiceId!, {
        line_number: Number(invoiceLineForm.line_number),
        description: invoiceLineForm.description.trim(),
        product_id: invoiceLineForm.product_id ? Number(invoiceLineForm.product_id) : null,
        purchase_order_item_id: invoiceLineForm.purchase_order_item_id
          ? Number(invoiceLineForm.purchase_order_item_id)
          : null,
        quantity: invoiceLineForm.quantity,
        unit_price: invoiceLineForm.unit_price,
        tax_rate: invoiceLineForm.tax_rate,
      }),
    onSuccess: async () => {
      await Promise.all([invoiceLinesQuery.refetch(), invoiceMatchQuery.refetch()]);
      setInvoiceLineError("");
      setInvoiceLineForm((f) => ({
        ...f,
        line_number: String(Number(f.line_number) + 1),
        description: "",
        product_id: "",
        purchase_order_item_id: "",
        quantity: "1",
        unit_price: "0.00",
        tax_rate: "0.00",
      }));
    },
    onError: (e) => setInvoiceLineError(errorMessage(e)),
  });
  const approveInvoiceMutation = useMutation({
    mutationFn: (id: number) =>
      erpApi.purchases.supplierInvoiceDrafts.approve<{ id: number; status: string; side_effects: string }>(id),
    onSuccess: async () => {
      await Promise.all([invoiceDraftsQuery.refetch(), invoiceMatchQuery.refetch()]);
    },
  });
  const suppliersQuery = useQuery({
    queryKey: queryKeys.crm.suppliers({ page_size: 100 }),
    queryFn: () => erpApi.crm.suppliers.list<Supplier[]>(),
  });
  const productsQuery = useQuery({
    queryKey: queryKeys.catalog.products(),
    queryFn: () => erpApi.catalog.products.list<Product[]>(),
  });
  const warehousesQuery = useQuery({
    queryKey: queryKeys.inventory.warehouses(),
    queryFn: () => erpApi.inventory.warehouses.list<Warehouse[]>(),
  });
  const suppliers = suppliersQuery.data ?? [];
  const products = (productsQuery.data ?? []).filter((p) => p.is_active);
  const warehouses = (warehousesQuery.data ?? []).filter((w) => w.is_active);
  const supplierById = useMemo(() => new Map(suppliers.map((s) => [s.id, s])), [suppliers]);
  const orders = ordersQuery.data ?? [];
  const createMutation = useMutation({
    mutationFn: () =>
      erpApi.purchases.orders.create<PurchaseOrder, Record<string, unknown>>({
        supplier_id: Number(supplierId),
        order_number: orderNumber.trim(),
        order_date: orderDate,
        expected_delivery_date: expectedDate || null,
        currency: "MAD",
        discount,
        notes: notes.trim(),
        items: lines.map((line) => ({
          product_id: Number(line.product_id),
          quantity: line.quantity,
          unit_cost: line.unit_cost,
        })),
      }),
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: queryKeys.purchases.all });
      setIsOpen(false);
      resetForm();
    },
    onError: (e) => setFormError(errorMessage(e)),
  });
  const submitMutation = useMutation({
    mutationFn: (id: number) => erpApi.purchases.orders.submit<PurchaseOrder>(id),
    onSuccess: () => client.invalidateQueries({ queryKey: queryKeys.purchases.all }),
  });
  const approveMutation = useMutation({
    mutationFn: (id: number) => erpApi.purchases.orders.approve<PurchaseOrder>(id),
    onSuccess: () => client.invalidateQueries({ queryKey: queryKeys.purchases.all }),
  });
  const cancelMutation = useMutation({
    mutationFn: (id: number) => erpApi.purchases.orders.cancel<PurchaseOrder>(id),
    onSuccess: () => client.invalidateQueries({ queryKey: queryKeys.purchases.all }),
  });
  const receiveMutation = useMutation({
    mutationFn: () =>
      erpApi.purchases.orders.receive<unknown, Record<string, unknown>>(receivingOrder!.id, {
        warehouse_id: Number(warehouseId),
        idempotency_key: receiptKey,
        items: receivingOrder!.items
          .filter((line) => Number(receiveQuantities[line.id] ?? 0) > 0)
          .map((line) => ({ purchase_order_item_id: line.id, quantity: receiveQuantities[line.id] })),
      }),
    onSuccess: async () => {
      await Promise.all([
        client.invalidateQueries({ queryKey: queryKeys.purchases.all }),
        client.invalidateQueries({ queryKey: queryKeys.inventory.all }),
        client.invalidateQueries({ queryKey: queryKeys.reports.all }),
      ]);
      setReceivingOrder(null);
      setReceiveError("");
      setReceiptKey("");
    },
    onError: (e) => setReceiveError(errorMessage(e)),
  });
  function resetForm() {
    setSupplierId("");
    setOrderNumber(`PO-${localDateStamp(new Date())}-${String(Date.now()).slice(-5)}`);
    setOrderDate(localDate(new Date()));
    setExpectedDate("");
    setDiscount("0.00");
    setNotes("");
    setLines([{ ...blankLine }]);
    setFormError("");
  }
  function openCreate() {
    resetForm();
    setIsOpen(true);
  }
  function openReceive(order: PurchaseOrder) {
    setReceivingOrder(order);
    setReceiptKey(`GR-${crypto.randomUUID()}`);
    setWarehouseId(
      String(
        warehouses.find((w) => (w as Warehouse & { is_default?: boolean }).is_default)?.id ?? warehouses[0]?.id ?? "",
      ),
    );
    setReceiveQuantities(
      Object.fromEntries(
        order.items.map((line) => [
          line.id,
          String(Math.max(0, Number(line.quantity) - Number(line.received_quantity))),
        ]),
      ),
    );
    setReceiveError("");
  }
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFormError("");
    if (!supplierId) {
      setFormError(t("purchases.error.supplier"));
      return;
    }
    if (!orderNumber.trim()) {
      setFormError(t("purchases.error.orderNumber"));
      return;
    }
    if (expectedDate && expectedDate < orderDate) {
      setFormError(t("purchases.error.expectedDate"));
      return;
    }
    if (
      !lines.length ||
      lines.some(
        (line) =>
          !line.product_id ||
          !Number.isFinite(Number(line.quantity)) ||
          Number(line.quantity) <= 0 ||
          !Number.isFinite(Number(line.unit_cost)) ||
          Number(line.unit_cost) < 0,
      )
    ) {
      setFormError(t("purchases.error.lines"));
      return;
    }
    const subtotal = lines.reduce((sum, line) => sum + Number(line.quantity) * Number(line.unit_cost), 0);
    if (!Number.isFinite(Number(discount)) || Number(discount) < 0 || Number(discount) > subtotal) {
      setFormError(t("purchases.error.discount"));
      return;
    }
    createMutation.mutate();
  }
  function submitReceipt(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setReceiveError("");
    if (!warehouseId) {
      setReceiveError(t("purchases.error.warehouse"));
      return;
    }
    const invalid = receivingOrder?.items.some((line) => {
      const qty = Number(receiveQuantities[line.id] ?? 0);
      return !Number.isFinite(qty) || qty < 0 || qty > Number(line.quantity) - Number(line.received_quantity);
    });
    if (invalid) {
      setReceiveError(t("purchases.error.receiveQuantities"));
      return;
    }
    if (!receivingOrder?.items.some((line) => Number(receiveQuantities[line.id] ?? 0) > 0)) {
      setReceiveError(t("purchases.error.receiveNone"));
      return;
    }
    receiveMutation.mutate();
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <p className="text-sm font-medium text-slate-500">{t("purchases.eyebrow")}</p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-slate-950">{t("purchases.title")}</h1>
          <p className="mt-1 text-sm text-slate-500">{t("purchases.subtitle")}</p>
        </div>
        <button
          onClick={openCreate}
          disabled={suppliersQuery.isLoading || productsQuery.isLoading || !suppliers.length || !products.length}
          title={!suppliers.length || !products.length ? t("purchases.newOrderDisabled") : t("purchases.newOrderHint")}
          className="btn-primary disabled:opacity-50"
        >
          <Plus size={17} /> {t("purchases.newOrder")}
        </button>
      </div>
      <section className="grid gap-4 sm:grid-cols-3">
        <article className="card p-5">
          <p className="text-sm text-slate-500">{t("purchases.kpi.loaded")}</p>
          <p className="mt-3 text-2xl font-semibold text-slate-950">{orders.length}</p>
        </article>
        <article className="card p-5">
          <p className="text-sm text-slate-500">{t("purchases.kpi.awaitingApproval")}</p>
          <p className="mt-3 text-2xl font-semibold text-amber-600">
            {orders.filter((o) => o.status === "SUBMITTED").length}
          </p>
        </article>
        <article className="card p-5">
          <p className="text-sm text-slate-500">{t("purchases.kpi.partiallyReceived")}</p>
          <p className="mt-3 text-2xl font-semibold text-brand-600">
            {orders.filter((o) => o.status === "PARTIALLY_RECEIVED").length}
          </p>
        </article>
      </section>
      {(ordersQuery.error ||
        invoiceDraftsQuery.error ||
        suppliersQuery.error ||
        productsQuery.error ||
        warehousesQuery.error ||
        submitMutation.error ||
        approveMutation.error ||
        cancelMutation.error ||
        receiveMutation.error) && (
        <div
          role="alert"
          className="flex flex-col gap-2 rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700"
        >
          <p>
            {errorMessage(
              ordersQuery.error ??
                invoiceDraftsQuery.error ??
                suppliersQuery.error ??
                productsQuery.error ??
                warehousesQuery.error ??
                submitMutation.error ??
                approveMutation.error ??
                cancelMutation.error ??
                receiveMutation.error,
            )}
          </p>
          <div className="flex flex-wrap gap-3 text-xs font-semibold">
            <button type="button" onClick={() => void ordersQuery.refetch()} className="underline underline-offset-2">
              {t("purchases.retryOrders")}
            </button>
            <button
              type="button"
              onClick={() => void suppliersQuery.refetch()}
              className="underline underline-offset-2"
            >
              {t("purchases.retrySuppliers")}
            </button>
            <button type="button" onClick={() => void productsQuery.refetch()} className="underline underline-offset-2">
              {t("purchases.retryProducts")}
            </button>
            <button
              type="button"
              onClick={() => void warehousesQuery.refetch()}
              className="underline underline-offset-2"
            >
              {t("purchases.retryWarehouses")}
            </button>
          </div>
        </div>
      )}
      {(suppliersQuery.isLoading || productsQuery.isLoading || warehousesQuery.isLoading) && (
        <p role="status" className="text-xs text-slate-500">
          {t("purchases.loadingOptions")}
        </p>
      )}
      <section className="card overflow-hidden">
        <div className="flex flex-col gap-3 border-b border-slate-100 p-5 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="font-semibold text-slate-900">{t("purchases.register.title")}</h2>
            <p className="mt-1 text-sm text-slate-500">{t("purchases.register.subtitle")}</p>
          </div>
          <div className="flex flex-wrap gap-2">
            <label className="flex items-center gap-2 rounded-xl border border-slate-200 px-3 py-2">
              <Search size={15} className="text-slate-400" />
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder={t("purchases.searchPlaceholder")}
                className="w-40 text-sm outline-none"
              />
            </label>
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="rounded-xl border border-slate-200 px-3 py-2 text-sm"
            >
              <option value="all">{t("common.allStatuses")}</option>
              {["DRAFT", "SUBMITTED", "APPROVED", "PARTIALLY_RECEIVED", "RECEIVED", "CANCELLED"].map((s) => (
                <option key={s} value={s}>
                  {labelFor("purchases.status", s)}
                </option>
              ))}
            </select>
          </div>
        </div>
        {ordersQuery.isLoading ? (
          <div className="p-10 text-center text-sm text-slate-500">{t("purchases.loadingOrders")}</div>
        ) : orders.length === 0 ? (
          <div className="p-10 text-center">
            <p className="font-medium text-slate-700">{t("purchases.empty.title")}</p>
            <p className="mt-1 text-sm text-slate-500">{t("purchases.empty.subtitle")}</p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[900px] text-start text-sm">
              <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-5 py-3">{t("purchases.col.order")}</th>
                  <th className="px-5 py-3">{t("purchases.col.supplier")}</th>
                  <th className="px-5 py-3">{t("purchases.col.orderDate")}</th>
                  <th className="px-5 py-3">{t("purchases.col.expected")}</th>
                  <th className="px-5 py-3">{t("purchases.col.amounts")}</th>
                  <th className="px-5 py-3">{t("purchases.col.status")}</th>
                  <th className="px-5 py-3 text-end">{t("common.actions")}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {orders
                  .filter((o) => {
                    const term = search.trim().toLowerCase();
                    return (
                      !term ||
                      o.order_number.toLowerCase().includes(term) ||
                      (supplierById.get(o.supplier_id)?.name ?? "").toLowerCase().includes(term)
                    );
                  })
                  .map((order) => (
                    <tr key={order.id}>
                      <td className="px-5 py-4 font-semibold text-slate-800">
                        {order.order_number}
                        <p className="mt-1 text-xs font-normal text-slate-400">
                          {t("purchases.lineCount", { count: order.items.length })}
                        </p>
                      </td>
                      <td className="px-5 py-4 text-slate-600">
                        {supplierById.get(order.supplier_id)?.name ??
                          t("purchases.supplierFallback", { id: order.supplier_id })}
                      </td>
                      <td className="px-5 py-4 text-slate-500">{order.order_date}</td>
                      <td className="px-5 py-4 text-slate-500">{order.expected_delivery_date ?? "—"}</td>
                      <td className="px-5 py-4">
                        <p className="font-medium text-slate-700">
                          {t("purchases.amount.ht", { amount: formatMoney(order.subtotal, order.currency) })}
                        </p>
                        <p className="mt-1 text-xs text-slate-500">
                          {t("purchases.amount.vat", { amount: formatMoney(order.tax_total, order.currency) })}
                        </p>
                        <p className="mt-1 font-semibold text-slate-900">
                          {t("purchases.amount.ttc", { amount: formatMoney(order.total, order.currency) })}
                        </p>
                      </td>
                      <td className="px-5 py-4">
                        <StatusBadge status={order.status}>{labelFor("purchases.status", order.status)}</StatusBadge>
                      </td>
                      <td className="px-5 py-4">
                        <div className="flex justify-end gap-1">
                          {order.status === "DRAFT" && (
                            <button
                              onClick={() => submitMutation.mutate(order.id)}
                              disabled={submitMutation.isPending}
                              className="rounded-lg px-2 py-1 text-xs font-semibold text-brand-600 hover:bg-brand-50"
                            >
                              {t("purchases.action.submit")}
                            </button>
                          )}
                          {order.status === "SUBMITTED" && (
                            <button
                              onClick={() => approveMutation.mutate(order.id)}
                              disabled={approveMutation.isPending}
                              className="rounded-lg p-2 text-emerald-600 hover:bg-emerald-50"
                              title={t("purchases.action.approve")}
                              aria-label={t("purchases.action.approve")}
                            >
                              <CheckCircle2 size={17} />
                            </button>
                          )}
                          {["APPROVED", "PARTIALLY_RECEIVED"].includes(order.status) && (
                            <button
                              onClick={() => openReceive(order)}
                              title={
                                warehouses.length
                                  ? t("purchases.action.receive")
                                  : t("purchases.action.receiveDisabled")
                              }
                              disabled={!warehouses.length || warehousesQuery.isLoading}
                              className="rounded-lg p-2 text-brand-600 hover:bg-brand-50 disabled:cursor-not-allowed disabled:opacity-40"
                            >
                              <PackageCheck size={17} />
                            </button>
                          )}
                          {["DRAFT", "SUBMITTED", "APPROVED"].includes(order.status) && (
                            <button
                              onClick={() => {
                                void confirm({
                                  message: t("purchases.confirmCancel", { number: order.order_number }),
                                  danger: true,
                                }).then((confirmed) => {
                                  if (confirmed) cancelMutation.mutate(order.id);
                                });
                              }}
                              disabled={cancelMutation.isPending}
                              className="rounded-lg px-2 py-1 text-xs font-semibold text-rose-600 hover:bg-rose-50"
                            >
                              {t("common.cancel")}
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
      <section className="card overflow-hidden">
        <div className="border-b border-slate-100 px-5 py-4">
          <h2 className="font-semibold text-slate-900">{t("purchases.drafts.title")}</h2>
          <p className="mt-1 text-xs text-slate-500">{t("purchases.drafts.subtitle")}</p>
        </div>
        {invoiceDraftsQuery.isLoading ? (
          <p className="p-5 text-sm text-slate-500">{t("purchases.drafts.loading")}</p>
        ) : invoiceDraftsQuery.isError ? (
          <div className="p-5 text-sm text-rose-700">
            <p>{t("purchases.drafts.loadError")}</p>
            <button
              type="button"
              onClick={() => void invoiceDraftsQuery.refetch()}
              className="mt-2 font-semibold underline"
            >
              {t("common.retry")}
            </button>
          </div>
        ) : !invoiceDraftsQuery.data?.length ? (
          <p className="p-5 text-sm text-slate-500">{t("purchases.drafts.empty")}</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[700px] text-start text-sm">
              <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-5 py-3">{t("purchases.drafts.col.invoice")}</th>
                  <th className="px-5 py-3">{t("purchases.col.supplier")}</th>
                  <th className="px-5 py-3">{t("purchases.drafts.col.invoiceDate")}</th>
                  <th className="px-5 py-3">{t("purchases.drafts.col.total")}</th>
                  <th className="px-5 py-3">{t("purchases.col.status")}</th>
                  <th className="px-5 py-3" />
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {invoiceDraftsQuery.data.map((draft) => (
                  <tr key={draft.id} className={selectedInvoiceId === draft.id ? "bg-brand-50/40" : ""}>
                    <td className="px-5 py-3 font-medium text-slate-800">{draft.invoice_number}</td>
                    <td className="px-5 py-3 text-slate-600">
                      {supplierById.get(draft.supplier_id)?.name ??
                        t("purchases.supplierFallback", { id: draft.supplier_id })}
                    </td>
                    <td className="px-5 py-3 text-slate-600">{draft.invoice_date}</td>
                    <td className="px-5 py-3 font-medium text-slate-800">{formatMoney(draft.total, draft.currency)}</td>
                    <td className="px-5 py-3">
                      <StatusBadge status={draft.status}>
                        {labelFor("purchases.invoiceStatus", draft.status)}
                      </StatusBadge>
                    </td>
                    <td className="px-5 py-3 text-end">
                      <button
                        type="button"
                        onClick={() => setSelectedInvoiceId(selectedInvoiceId === draft.id ? null : draft.id)}
                        className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-semibold text-brand-700 hover:bg-brand-50"
                      >
                        {selectedInvoiceId === draft.id
                          ? t("purchases.drafts.closeReview")
                          : t("purchases.drafts.review")}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
      {selectedInvoice && (
        <section className="card space-y-5 p-5">
          <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-start">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wide text-brand-600">
                {t("purchases.match.eyebrow")}
              </p>
              <h2 className="mt-1 text-lg font-semibold text-slate-950">{selectedInvoice.invoice_number}</h2>
              <p className="mt-1 text-sm text-slate-500">
                {t("purchases.match.summary", {
                  supplier: selectedInvoice.supplier_id,
                  total: formatMoney(selectedInvoice.total, selectedInvoice.currency),
                  po: selectedInvoice.purchase_order ?? t("purchases.match.notLinked"),
                })}
              </p>
            </div>
            <button
              type="button"
              onClick={() => setSelectedInvoiceId(null)}
              className="self-start rounded-lg p-2 text-slate-400 hover:bg-slate-100"
              aria-label={t("purchases.match.closeReview")}
            >
              <X size={18} />
            </button>
          </div>
          {!selectedInvoice.purchase_order && selectedInvoice.status === "DRAFT" && (
            <div className="rounded-xl border border-amber-200 bg-amber-50 p-4">
              <p className="text-sm font-semibold text-amber-900">{t("purchases.match.linkTitle")}</p>
              <p className="mt-1 text-xs text-amber-800">{t("purchases.match.linkHint")}</p>
              <div className="mt-3 flex flex-col gap-2 sm:flex-row">
                <select
                  value={invoiceOrderId}
                  onChange={(e) => setInvoiceOrderId(e.target.value)}
                  className="min-w-0 flex-1 rounded-lg border border-amber-200 bg-white px-3 py-2 text-sm"
                >
                  <option value="">{t("purchases.match.selectOrder")}</option>
                  {(eligibleOrdersQuery.data ?? [])
                    .filter(
                      (o) =>
                        o.supplier_id === selectedInvoice.supplier_id &&
                        ["APPROVED", "PARTIALLY_RECEIVED", "RECEIVED"].includes(o.status),
                    )
                    .map((o) => (
                      <option key={o.id} value={o.id}>
                        {o.order_number} · {labelFor("purchases.status", o.status)} · {formatMoney(o.total, o.currency)}
                      </option>
                    ))}
                </select>
                <button
                  type="button"
                  disabled={!invoiceOrderId || linkInvoiceOrderMutation.isPending}
                  onClick={() => linkInvoiceOrderMutation.mutate()}
                  className="btn-primary disabled:opacity-40"
                >
                  {linkInvoiceOrderMutation.isPending ? t("purchases.match.linking") : t("purchases.match.linkOrder")}
                </button>
              </div>
              {linkInvoiceOrderMutation.error && (
                <p role="alert" className="mt-2 text-xs text-rose-700">
                  {errorMessage(linkInvoiceOrderMutation.error)}
                </p>
              )}
              {eligibleOrdersQuery.isError && (
                <p className="mt-2 text-xs text-rose-700">{t("purchases.match.ordersLoadError")}</p>
              )}
            </div>
          )}
          <div className="grid gap-3 sm:grid-cols-3">
            <article className="rounded-xl bg-slate-50 p-3">
              <p className="text-xs text-slate-500">{t("purchases.match.invoiceLines")}</p>
              <p className="mt-1 text-xl font-semibold text-slate-900">{invoiceLinesQuery.data?.length ?? 0}</p>
            </article>
            <article className="rounded-xl bg-slate-50 p-3">
              <p className="text-xs text-slate-500">{t("purchases.match.matchingStatus")}</p>
              <p
                className={`mt-1 text-lg font-semibold ${invoiceMatchQuery.data?.status === "MATCHED" ? "text-emerald-700" : "text-amber-700"}`}
              >
                {invoiceMatchQuery.data
                  ? labelFor("purchases.matchStatus", invoiceMatchQuery.data.status)
                  : invoiceMatchQuery.isLoading
                    ? t("purchases.match.checking")
                    : t("purchases.match.notChecked")}
              </p>
            </article>
            <article className="rounded-xl bg-slate-50 p-3">
              <p className="text-xs text-slate-500">{t("purchases.match.headerCheck")}</p>
              <p
                className={`mt-1 text-lg font-semibold ${invoiceMatchQuery.data?.header_total_match ? "text-emerald-700" : "text-slate-700"}`}
              >
                {invoiceMatchQuery.data
                  ? invoiceMatchQuery.data.header_total_match
                    ? t("purchases.match.matched")
                    : t("purchases.match.variance")
                  : "—"}
              </p>
            </article>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[680px] text-start text-sm">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-3 py-2">{t("purchases.match.col.line")}</th>
                  <th className="px-3 py-2">{t("purchases.match.col.qty")}</th>
                  <th className="px-3 py-2">{t("purchases.match.col.unitPrice")}</th>
                  <th className="px-3 py-2">{t("purchases.match.col.vat")}</th>
                  <th className="px-3 py-2">{t("purchases.match.col.lineTotal")}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {(invoiceLinesQuery.data ?? []).map((line) => (
                  <tr key={line.id}>
                    <td className="px-3 py-3">
                      <p className="font-medium text-slate-800">{line.description}</p>
                      <p className="text-xs text-slate-400">
                        {t("purchases.match.lineRef", {
                          number: line.line_number,
                          poLine: line.purchase_order_item_id ?? t("purchases.match.unlinked"),
                        })}
                      </p>
                    </td>
                    <td className="px-3 py-3">{formatNumber(line.quantity)}</td>
                    <td className="px-3 py-3">{line.unit_price}</td>
                    <td className="px-3 py-3">
                      {line.tax_rate}% · {line.tax_amount}
                    </td>
                    <td className="px-3 py-3 font-semibold">{line.line_total}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {invoiceLinesQuery.isLoading && (
              <p className="p-4 text-sm text-slate-500">{t("purchases.match.loadingLines")}</p>
            )}
            {!invoiceLinesQuery.isLoading && !invoiceLinesQuery.data?.length && (
              <p className="p-4 text-sm text-slate-500">{t("purchases.match.noLines")}</p>
            )}
          </div>
          {selectedInvoice.status === "DRAFT" && (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                setInvoiceLineError("");
                if (
                  !invoiceLineForm.description.trim() ||
                  Number(invoiceLineForm.quantity) <= 0 ||
                  Number(invoiceLineForm.unit_price) < 0 ||
                  Number(invoiceLineForm.tax_rate) < 0 ||
                  Number(invoiceLineForm.tax_rate) > 100
                ) {
                  setInvoiceLineError(t("purchases.match.lineError"));
                  return;
                }
                addInvoiceLineMutation.mutate();
              }}
              className="rounded-xl border border-slate-200 p-4"
            >
              <h3 className="mb-3 text-sm font-semibold text-slate-900">{t("purchases.match.addLineTitle")}</h3>
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <label className="text-xs font-medium text-slate-600">
                  {t("purchases.match.lineNumber")}
                  <input
                    required
                    type="number"
                    min="1"
                    value={invoiceLineForm.line_number}
                    onChange={(e) => setInvoiceLineForm((f) => ({ ...f, line_number: e.target.value }))}
                    className="mt-1 w-full rounded-lg border border-slate-200 px-2 py-2 text-sm"
                  />
                </label>
                <label className="text-xs font-medium text-slate-600">
                  {t("purchases.match.description")}
                  <input
                    required
                    value={invoiceLineForm.description}
                    onChange={(e) => setInvoiceLineForm((f) => ({ ...f, description: e.target.value }))}
                    className="mt-1 w-full rounded-lg border border-slate-200 px-2 py-2 text-sm"
                  />
                </label>
                <label className="text-xs font-medium text-slate-600">
                  {t("purchases.match.productOptional")}
                  <select
                    value={invoiceLineForm.product_id}
                    onChange={(e) => setInvoiceLineForm((f) => ({ ...f, product_id: e.target.value }))}
                    className="mt-1 w-full rounded-lg border border-slate-200 px-2 py-2 text-sm"
                  >
                    <option value="">{t("purchases.match.notSelected")}</option>
                    {products.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.name}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="text-xs font-medium text-slate-600">
                  {t("purchases.match.poLineId")}
                  <input
                    type="number"
                    min="1"
                    value={invoiceLineForm.purchase_order_item_id}
                    onChange={(e) => setInvoiceLineForm((f) => ({ ...f, purchase_order_item_id: e.target.value }))}
                    placeholder={t("purchases.match.optional")}
                    className="mt-1 w-full rounded-lg border border-slate-200 px-2 py-2 text-sm"
                  />
                </label>
                <label className="text-xs font-medium text-slate-600">
                  {t("purchases.match.quantity")}
                  <input
                    required
                    type="number"
                    min="0.001"
                    step="0.001"
                    value={invoiceLineForm.quantity}
                    onChange={(e) => setInvoiceLineForm((f) => ({ ...f, quantity: e.target.value }))}
                    className="mt-1 w-full rounded-lg border border-slate-200 px-2 py-2 text-sm"
                  />
                </label>
                <label className="text-xs font-medium text-slate-600">
                  {t("purchases.match.unitPrice")}
                  <input
                    required
                    type="number"
                    min="0"
                    step="0.01"
                    value={invoiceLineForm.unit_price}
                    onChange={(e) => setInvoiceLineForm((f) => ({ ...f, unit_price: e.target.value }))}
                    className="mt-1 w-full rounded-lg border border-slate-200 px-2 py-2 text-sm"
                  />
                </label>
                <label className="text-xs font-medium text-slate-600">
                  {t("purchases.match.vatRate")}
                  <input
                    required
                    type="number"
                    min="0"
                    max="100"
                    step="0.01"
                    value={invoiceLineForm.tax_rate}
                    onChange={(e) => setInvoiceLineForm((f) => ({ ...f, tax_rate: e.target.value }))}
                    className="mt-1 w-full rounded-lg border border-slate-200 px-2 py-2 text-sm"
                  />
                </label>
                <div className="flex items-end">
                  <button type="submit" disabled={addInvoiceLineMutation.isPending} className="btn-primary w-full">
                    {addInvoiceLineMutation.isPending ? t("purchases.match.adding") : t("purchases.match.addLine")}
                  </button>
                </div>
              </div>
              {invoiceLineError && (
                <p role="alert" className="mt-3 text-sm text-rose-700">
                  {invoiceLineError}
                </p>
              )}
            </form>
          )}
          {invoiceMatchQuery.isError && (
            <p role="alert" className="text-sm text-rose-700">
              {errorMessage(invoiceMatchQuery.error)}
            </p>
          )}
          {invoiceMatchQuery.data && (
            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-semibold text-slate-900">{t("purchases.match.details")}</h3>
                <button
                  type="button"
                  onClick={() => void invoiceMatchQuery.refetch()}
                  className="text-xs font-semibold text-brand-700 underline"
                >
                  {t("purchases.match.refresh")}
                </button>
              </div>
              {invoiceMatchQuery.data.lines.map((line) => (
                <div
                  key={line.invoice_line_id}
                  className="flex flex-col justify-between gap-2 rounded-lg border border-slate-100 p-3 sm:flex-row sm:items-center"
                >
                  <div>
                    <p className="text-sm font-medium text-slate-800">
                      {t("purchases.match.detailLine", {
                        line: line.invoice_line_id,
                        poLine: line.purchase_order_item_id ?? "—",
                      })}
                    </p>
                    <p className="mt-1 text-xs text-slate-500">
                      {line.reason ??
                        t("purchases.match.quantities", {
                          ordered: formatNumber(line.ordered_quantity),
                          received: formatNumber(line.received_quantity),
                          invoiced: formatNumber(line.invoiced_quantity),
                        })}
                    </p>
                    {line.quantity_match === undefined ? (
                      <p className="text-xs text-slate-500">
                        {t("purchases.match.checks", {
                          price: line.price_match ? "✓" : "✕",
                          vat: line.tax_match ? "✓" : "✕",
                          quantity: line.quantity_match ? "✓" : "✕",
                        })}
                      </p>
                    ) : (
                      <div className="mt-2 grid gap-2 sm:grid-cols-3">
                        {[
                          {
                            key: "quantity",
                            label: t("purchases.match.cell.quantity"),
                            ok: line.quantity_match,
                            tone: "rose",
                            detail: t("purchases.match.cell.qtyDetail", {
                              invoiced: formatNumber(
                                line.total_invoiced_quantity_for_po_line ?? line.invoiced_quantity,
                              ),
                              received: formatNumber(line.received_quantity),
                            }),
                            diff: formatSignedDifference(
                              line.total_invoiced_quantity_for_po_line ?? line.invoiced_quantity,
                              line.received_quantity,
                              0,
                              3,
                            ),
                          },
                          {
                            key: "price",
                            label: t("purchases.match.cell.price"),
                            ok: line.price_match,
                            tone: "amber",
                            detail: t("purchases.match.cell.priceDetail", {
                              invoiced: formatMoney(line.invoiced_unit_price, selectedInvoice.currency),
                              ordered: formatMoney(line.ordered_unit_price, selectedInvoice.currency),
                            }),
                            diff: formatSignedDifference(line.invoiced_unit_price, line.ordered_unit_price),
                          },
                          {
                            key: "vat",
                            label: t("purchases.match.cell.vat"),
                            ok: line.tax_match,
                            tone: "amber",
                            detail: t("purchases.match.cell.vatDetail", {
                              invoiced: formatNumber(line.invoiced_tax_rate),
                              ordered: formatNumber(line.ordered_tax_rate),
                            }),
                            diff: formatSignedDifference(line.invoiced_tax_rate, line.ordered_tax_rate),
                          },
                        ].map((cell) => (
                          <div
                            key={cell.key}
                            className={`rounded-md px-2.5 py-1.5 text-xs ${
                              cell.ok
                                ? "bg-slate-50 text-slate-600"
                                : cell.tone === "rose"
                                  ? "bg-rose-50 text-rose-800 ring-1 ring-rose-200"
                                  : "bg-amber-50 text-amber-800 ring-1 ring-amber-200"
                            }`}
                          >
                            <p className="flex items-center justify-between gap-2 font-semibold">
                              <span>{cell.label}</span>
                              <span dir="ltr">{cell.ok ? "✓" : (cell.diff ?? "✕")}</span>
                            </p>
                            <p className="mt-0.5">{cell.detail}</p>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                  <StatusBadge status={line.status}>{labelFor("purchases.matchStatus", line.status)}</StatusBadge>
                </div>
              ))}
            </div>
          )}
          <div className="flex flex-col justify-between gap-3 border-t border-slate-100 pt-4 sm:flex-row sm:items-center">
            <p className="text-xs text-slate-500">{t("purchases.match.footer")}</p>
            <button
              type="button"
              onClick={() => approveInvoiceMutation.mutate(selectedInvoice.id)}
              disabled={
                selectedInvoice.status !== "DRAFT" ||
                !invoiceMatchQuery.data?.approval_allowed ||
                approveInvoiceMutation.isPending
              }
              className="btn-primary disabled:opacity-40"
            >
              {approveInvoiceMutation.isPending ? t("purchases.match.reviewing") : t("purchases.match.approve")}
            </button>
          </div>
          {approveInvoiceMutation.error && (
            <p role="alert" className="text-sm text-rose-700">
              {errorMessage(approveInvoiceMutation.error)}
            </p>
          )}
        </section>
      )}
      {isOpen && (
        <div
          className="fixed inset-0 z-40 flex items-center justify-center overflow-y-auto bg-slate-950/40 p-4"
          onMouseDown={(e) => {
            if (e.target === e.currentTarget) setIsOpen(false);
          }}
        >
          <section
            role="dialog"
            aria-modal="true"
            aria-labelledby="purchase-title"
            className="my-6 w-full max-w-2xl rounded-2xl bg-white p-6 shadow-2xl"
          >
            <div className="flex items-start justify-between">
              <div>
                <h2 id="purchase-title" className="text-lg font-semibold text-slate-950">
                  {t("purchases.create.title")}
                </h2>
                <p className="mt-1 text-sm text-slate-500">{t("purchases.create.subtitle")}</p>
              </div>
              <button
                onClick={() => setIsOpen(false)}
                aria-label={t("common.close")}
                className="rounded-lg p-2 text-slate-400 hover:bg-slate-100"
              >
                <X size={18} />
              </button>
            </div>
            <form onSubmit={submit} className="mt-5 space-y-4">
              <div className="grid gap-4 sm:grid-cols-2">
                <label className="block text-sm font-medium text-slate-700">
                  {t("purchases.create.supplier")}
                  <select
                    required
                    value={supplierId}
                    onChange={(e) => setSupplierId(e.target.value)}
                    className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5"
                  >
                    <option value="">{t("purchases.create.selectSupplier")}</option>
                    {suppliers
                      .filter((s) => s.is_active)
                      .map((s) => (
                        <option key={s.id} value={s.id}>
                          {s.name}
                        </option>
                      ))}
                  </select>
                </label>
                <label className="block text-sm font-medium text-slate-700">
                  {t("purchases.create.orderNumber")}
                  <input
                    required
                    value={orderNumber}
                    onChange={(e) => setOrderNumber(e.target.value)}
                    className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5"
                  />
                </label>
                <label className="block text-sm font-medium text-slate-700">
                  {t("purchases.create.orderDate")}
                  <input
                    required
                    type="date"
                    value={orderDate}
                    onChange={(e) => setOrderDate(e.target.value)}
                    className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5"
                  />
                </label>
                <label className="block text-sm font-medium text-slate-700">
                  {t("purchases.create.expectedDelivery")}
                  <input
                    type="date"
                    min={orderDate}
                    value={expectedDate}
                    onChange={(e) => setExpectedDate(e.target.value)}
                    className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5"
                  />
                </label>
              </div>
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-semibold text-slate-800">{t("purchases.create.items")}</h3>
                  <button
                    type="button"
                    onClick={() => setLines((current) => [...current, { ...blankLine }])}
                    className="text-xs font-semibold text-brand-600"
                  >
                    {t("purchases.create.addLine")}
                  </button>
                </div>
                {lines.map((line, index) => (
                  <div
                    key={index}
                    className="grid gap-2 rounded-xl border border-slate-100 p-3 sm:grid-cols-[1fr_100px_130px_auto]"
                  >
                    <select
                      required
                      aria-label={t("purchases.create.product")}
                      value={line.product_id}
                      onChange={(e) =>
                        setLines((current) =>
                          current.map((v, i) =>
                            i === index
                              ? {
                                  ...v,
                                  product_id: e.target.value,
                                  unit_cost:
                                    products.find((p) => p.id === Number(e.target.value))?.purchase_price ??
                                    v.unit_cost,
                                }
                              : v,
                          ),
                        )
                      }
                      className="min-w-0 rounded-lg border border-slate-200 px-2 py-2 text-sm"
                    >
                      <option value="">{t("purchases.create.selectProduct")}</option>
                      {products.map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.name} · {p.sku}
                        </option>
                      ))}
                    </select>
                    <input
                      aria-label={t("purchases.create.quantity")}
                      type="number"
                      min="0.001"
                      step="0.001"
                      value={line.quantity}
                      onChange={(e) =>
                        setLines((current) =>
                          current.map((v, i) => (i === index ? { ...v, quantity: e.target.value } : v)),
                        )
                      }
                      className="rounded-lg border border-slate-200 px-2 py-2 text-sm"
                    />
                    <input
                      aria-label={t("purchases.create.unitCost")}
                      type="number"
                      min="0"
                      step="0.01"
                      value={line.unit_cost}
                      onChange={(e) =>
                        setLines((current) =>
                          current.map((v, i) => (i === index ? { ...v, unit_cost: e.target.value } : v)),
                        )
                      }
                      className="rounded-lg border border-slate-200 px-2 py-2 text-sm"
                    />
                    <button
                      type="button"
                      disabled={lines.length === 1}
                      onClick={() => setLines((current) => current.filter((_, i) => i !== index))}
                      aria-label={t("purchases.create.removeLine")}
                      className="rounded-lg px-2 text-slate-400 hover:bg-rose-50 disabled:opacity-30"
                    >
                      <X size={16} />
                    </button>
                  </div>
                ))}
              </div>
              <div className="grid gap-4 sm:grid-cols-2">
                <label className="block text-sm font-medium text-slate-700">
                  {t("purchases.create.discount")}
                  <input
                    type="number"
                    min="0"
                    step="0.01"
                    value={discount}
                    onChange={(e) => setDiscount(e.target.value)}
                    className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5"
                  />
                </label>
                <label className="block text-sm font-medium text-slate-700">
                  {t("purchases.create.notes")}
                  <textarea
                    rows={1}
                    value={notes}
                    onChange={(e) => setNotes(e.target.value)}
                    className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5"
                  />
                </label>
              </div>
              {formError && (
                <p role="alert" className="rounded-lg bg-rose-50 p-3 text-sm text-rose-700">
                  {formError}
                </p>
              )}
              <div className="flex justify-end gap-3 border-t border-slate-100 pt-4">
                <button type="button" onClick={() => setIsOpen(false)} className="btn-secondary">
                  {t("common.cancel")}
                </button>
                <button type="submit" disabled={createMutation.isPending} className="btn-primary">
                  {createMutation.isPending ? t("purchases.create.creating") : t("purchases.create.submit")}
                </button>
              </div>
            </form>
          </section>
        </div>
      )}
      {receivingOrder && (
        <div className="fixed inset-0 z-40 flex items-center justify-center overflow-y-auto bg-slate-950/40 p-4">
          <section
            role="dialog"
            aria-modal="true"
            aria-labelledby="receive-title"
            className="my-6 w-full max-w-xl rounded-2xl bg-white p-6 shadow-2xl"
          >
            <div className="flex items-start justify-between">
              <div>
                <h2 id="receive-title" className="text-lg font-semibold text-slate-950">
                  {t("purchases.receive.title")}
                </h2>
                <p className="mt-1 text-sm text-slate-500">
                  {t("purchases.receive.subtitle", { number: receivingOrder.order_number })}
                </p>
              </div>
              <button
                onClick={() => setReceivingOrder(null)}
                aria-label={t("common.close")}
                className="rounded-lg p-2 text-slate-400"
              >
                <X size={18} />
              </button>
            </div>
            <form onSubmit={submitReceipt} className="mt-5 space-y-4">
              <label className="block text-sm font-medium text-slate-700">
                {t("purchases.receive.warehouse")}
                <select
                  required
                  value={warehouseId}
                  onChange={(e) => setWarehouseId(e.target.value)}
                  className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5"
                >
                  <option value="">{t("purchases.receive.selectWarehouse")}</option>
                  {warehouses.map((w) => (
                    <option key={w.id} value={w.id}>
                      {w.name}
                    </option>
                  ))}
                </select>
              </label>
              <div className="space-y-3">
                {receivingOrder.items.map((line) => {
                  const remaining = Number(line.quantity) - Number(line.received_quantity);
                  return (
                    <div
                      key={line.id}
                      className="grid grid-cols-[1fr_110px] items-center gap-3 rounded-xl border border-slate-100 p-3"
                    >
                      <div>
                        <p className="text-sm font-medium text-slate-800">{line.product_name}</p>
                        <p className="mt-1 text-xs text-slate-500">
                          {t("purchases.receive.lineInfo", {
                            remaining: formatNumber(remaining),
                            received: formatNumber(line.received_quantity),
                          })}
                        </p>
                      </div>
                      <input
                        aria-label={t("purchases.receive.quantityFor", { product: line.product_name })}
                        type="number"
                        min="0"
                        max={remaining}
                        step="0.001"
                        value={receiveQuantities[line.id] ?? "0"}
                        onChange={(e) => setReceiveQuantities((current) => ({ ...current, [line.id]: e.target.value }))}
                        className="w-full rounded-lg border border-slate-200 px-2 py-2 text-sm"
                      />
                    </div>
                  );
                })}
              </div>
              {receiveError && (
                <p role="alert" className="rounded-lg bg-rose-50 p-3 text-sm text-rose-700">
                  {receiveError}
                </p>
              )}
              <div className="flex justify-end gap-3 border-t border-slate-100 pt-4">
                <button type="button" onClick={() => setReceivingOrder(null)} className="btn-secondary">
                  {t("common.cancel")}
                </button>
                <button
                  type="submit"
                  disabled={receiveMutation.isPending || !warehouses.length}
                  className="btn-primary"
                >
                  {receiveMutation.isPending ? t("purchases.receive.posting") : t("purchases.receive.submit")}
                </button>
              </div>
            </form>
          </section>
        </div>
      )}
    </div>
  );
}
