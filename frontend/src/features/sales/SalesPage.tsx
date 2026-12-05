import { useMemo, useState } from "react";
import type { FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Eye, FileText, Plus, Search, X } from "lucide-react";
import { Link } from "react-router-dom";
import { erpApi } from "../../lib/erpApi";
import { queryKeys } from "../../lib/queryKeys";
import { apiErrorMessage as errorMessage } from "../../lib/errors";

interface Customer {
  id: number;
  name: string;
  email: string;
  is_active: boolean;
}
interface Product {
  id: number;
  name: string;
  sku: string;
  selling_price: string;
  unit: string;
  is_active: boolean;
}
interface SalesOrderItem {
  id: number;
  product_id: number;
  quantity: string;
  unit_price: string;
  subtotal: string;
}
interface SalesOrder {
  id: number;
  customer_id: number;
  order_number: string;
  status: string;
  subtotal: string;
  discount: string;
  total: string;
  notes: string;
  items: SalesOrderItem[];
  created_at: string;
}
interface Page<T> {
  count: number;
  results: T[];
}
type LineForm = { product_id: string; quantity: string; unit_price: string };
const blankLine: LineForm = { product_id: "", quantity: "1", unit_price: "0.00" };
function localDateStamp(date: Date) {
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, "0");
  const d = String(date.getDate()).padStart(2, "0");
  return `${y}${m}${d}`;
}

export default function SalesPage() {
  const client = useQueryClient();
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [isOpen, setIsOpen] = useState(false);
  const [selectedOrder, setSelectedOrder] = useState<SalesOrder | null>(null);
  const [customerId, setCustomerId] = useState("");
  const [orderNumber, setOrderNumber] = useState("");
  const [discount, setDiscount] = useState("0.00");
  const [notes, setNotes] = useState("");
  const [lines, setLines] = useState<LineForm[]>([{ ...blankLine }]);
  const [formError, setFormError] = useState("");

  const ordersQuery = useQuery({
    queryKey: queryKeys.sales.orders({ status: statusFilter, search }),
    queryFn: () =>
      erpApi.sales.orders.list<SalesOrder[]>({
        status: statusFilter === "all" ? undefined : statusFilter,
        search: search.trim() || undefined,
      }),
  });
  const customersQuery = useQuery({
    queryKey: queryKeys.crm.customers({ page_size: 100 }),
    queryFn: () => erpApi.crm.customers.list<Page<Customer>>({ page_size: 100 }),
  });
  const productsQuery = useQuery({
    queryKey: queryKeys.catalog.products(),
    queryFn: () => erpApi.catalog.products.list<Product[]>(),
  });
  const customers = customersQuery.data?.results ?? [];
  const products = (productsQuery.data ?? []).filter((p) => p.is_active);
  const customerById = useMemo(() => new Map(customers.map((c) => [c.id, c])), [customers]);
  const productById = useMemo(() => new Map(products.map((p) => [p.id, p])), [products]);
  const orders = ordersQuery.data ?? [];

  const createMutation = useMutation({
    mutationFn: () =>
      erpApi.sales.orders.create<SalesOrder, Record<string, unknown>>({
        customer_id: Number(customerId),
        order_number: orderNumber.trim(),
        discount,
        notes: notes.trim(),
        items: lines.map((line) => ({
          product_id: Number(line.product_id),
          quantity: line.quantity,
          unit_price: line.unit_price,
        })),
      }),
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: queryKeys.sales.all });
      setIsOpen(false);
      resetForm();
    },
    onError: (error) => setFormError(errorMessage(error)),
  });
  const confirmMutation = useMutation({
    mutationFn: (id: number) => erpApi.sales.orders.confirm<SalesOrder>(id),
    onSuccess: async () => {
      await Promise.all([
        client.invalidateQueries({ queryKey: queryKeys.sales.all }),
        client.invalidateQueries({ queryKey: queryKeys.inventory.all }),
        client.invalidateQueries({ queryKey: queryKeys.reports.all }),
      ]);
    },
  });
  const cancelMutation = useMutation({
    mutationFn: (id: number) => erpApi.sales.orders.cancel<SalesOrder>(id),
    onSuccess: async () => {
      await Promise.all([
        client.invalidateQueries({ queryKey: queryKeys.sales.all }),
        client.invalidateQueries({ queryKey: queryKeys.inventory.all }),
        client.invalidateQueries({ queryKey: queryKeys.reports.all }),
      ]);
    },
  });
  const invoiceMutation = useMutation({
    mutationFn: ({ id, due_date }: { id: number; due_date?: string }) =>
      erpApi.sales.orders.createInvoice(id, due_date ? { due_date } : {}),
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: queryKeys.sales.all });
    },
  });

  function resetForm() {
    setCustomerId("");
    setOrderNumber(`SO-${localDateStamp(new Date())}-${String(Date.now()).slice(-5)}`);
    setDiscount("0.00");
    setNotes("");
    setLines([{ ...blankLine }]);
    setFormError("");
  }
  function openCreate() {
    resetForm();
    setIsOpen(true);
  }
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFormError("");
    if (!customerId) {
      setFormError("Select a customer.");
      return;
    }
    if (!orderNumber.trim()) {
      setFormError("Order number is required.");
      return;
    }
    if (
      !lines.length ||
      lines.some(
        (line) =>
          !line.product_id ||
          Number(line.quantity) <= 0 ||
          !Number.isFinite(Number(line.quantity)) ||
          Number(line.unit_price) < 0 ||
          !Number.isFinite(Number(line.unit_price)),
      )
    ) {
      setFormError("Each line needs a product, a positive quantity, and a non-negative unit price.");
      return;
    }
    const subtotal = lines.reduce((sum, line) => sum + Number(line.quantity) * Number(line.unit_price), 0);
    if (!Number.isFinite(Number(discount)) || Number(discount) < 0 || Number(discount) > subtotal) {
      setFormError("Discount must be between zero and the order subtotal.");
      return;
    }
    createMutation.mutate();
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <p className="text-sm font-medium text-slate-500">Order management</p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-slate-950">Sales orders</h1>
          <p className="mt-1 text-sm text-slate-500">
            Create customer orders, reserve the workflow, and issue invoices.
          </p>
        </div>
        <button
          onClick={openCreate}
          disabled={!customers.length || !products.length}
          className="btn-primary disabled:opacity-50"
        >
          <Plus size={17} /> New sales order
        </button>
      </div>
      <section className="grid gap-4 sm:grid-cols-3">
        <article className="card p-5">
          <p className="text-sm text-slate-500">Orders loaded</p>
          <p className="mt-3 text-2xl font-semibold text-slate-950">{orders.length}</p>
        </article>
        <article className="card p-5">
          <p className="text-sm text-slate-500">Draft orders</p>
          <p className="mt-3 text-2xl font-semibold text-slate-950">
            {orders.filter((o) => o.status === "DRAFT").length}
          </p>
        </article>
        <article className="card p-5">
          <p className="text-sm text-slate-500">Confirmed orders</p>
          <p className="mt-3 text-2xl font-semibold text-emerald-600">
            {orders.filter((o) => o.status === "CONFIRMED").length}
          </p>
        </article>
      </section>
      {(ordersQuery.error || confirmMutation.error || cancelMutation.error || invoiceMutation.error) && (
        <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
          {errorMessage(ordersQuery.error ?? confirmMutation.error ?? cancelMutation.error ?? invoiceMutation.error)}
        </div>
      )}
      {confirmMutation.isPending || cancelMutation.isPending || invoiceMutation.isPending ? (
        <p className="text-sm text-slate-500" aria-live="polite">
          Updating order…
        </p>
      ) : null}
      {invoiceMutation.isSuccess && (
        <p role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-700">
          Invoice created successfully. Open Invoices &amp; Payments to download its PDF.
        </p>
      )}
      <section className="card overflow-hidden">
        <div className="flex flex-col gap-3 border-b border-slate-100 p-5 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="font-semibold text-slate-900">Sales orders</h2>
            <p className="mt-1 text-sm text-slate-500">Company orders and their current lifecycle status.</p>
          </div>
          <div className="flex flex-wrap gap-2">
            <label className="flex items-center gap-2 rounded-xl border border-slate-200 px-3 py-2">
              <Search size={15} className="text-slate-400" />
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Order number or status"
                className="w-40 text-sm outline-none"
              />
            </label>
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="rounded-xl border border-slate-200 px-3 py-2 text-sm"
            >
              <option value="all">All statuses</option>
              {["DRAFT", "CONFIRMATION_PENDING", "CONFIRMED", "CANCELLATION_PENDING", "CANCELLED"].map((s) => (
                <option key={s}>{s}</option>
              ))}
            </select>
          </div>
        </div>
        {ordersQuery.isLoading ? (
          <div className="p-10 text-center text-sm text-slate-500">Loading sales orders…</div>
        ) : orders.length === 0 ? (
          <div className="p-10 text-center">
            <p className="font-medium text-slate-700">No sales orders found</p>
            <p className="mt-1 text-sm text-slate-500">Create an order after adding customers and products.</p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[850px] text-left text-sm">
              <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-5 py-3">Order</th>
                  <th className="px-5 py-3">Customer</th>
                  <th className="px-5 py-3">Date</th>
                  <th className="px-5 py-3">Items</th>
                  <th className="px-5 py-3">Total</th>
                  <th className="px-5 py-3">Status</th>
                  <th className="px-5 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {orders.map((order) => (
                  <tr key={order.id}>
                    <td className="px-5 py-4 font-semibold text-slate-800">
                      <button
                        type="button"
                        onClick={() => setSelectedOrder(order)}
                        className="text-left text-brand-700 underline-offset-4 hover:underline focus:outline-none focus:ring-2 focus:ring-brand-500 rounded"
                      >
                        {order.order_number}
                      </button>
                    </td>
                    <td className="px-5 py-4 text-slate-600">
                      {customerById.get(order.customer_id)?.name ?? `Customer #${order.customer_id}`}
                    </td>
                    <td className="px-5 py-4 text-slate-500">{new Date(order.created_at).toLocaleDateString()}</td>
                    <td className="px-5 py-4 text-slate-600">{order.items.length}</td>
                    <td className="px-5 py-4 font-semibold">
                      {Number(order.total).toLocaleString(undefined, { style: "currency", currency: "MAD" })}
                    </td>
                    <td className="px-5 py-4">
                      <span
                        className={`rounded-full px-2.5 py-1 text-xs font-semibold ${order.status === "CONFIRMED" ? "bg-emerald-50 text-emerald-700" : order.status === "CANCELLED" ? "bg-slate-100 text-slate-500" : "bg-amber-50 text-amber-700"}`}
                      >
                        {order.status.replaceAll("_", " ")}
                      </span>
                    </td>
                    <td className="px-5 py-4">
                      <div className="flex justify-end gap-1">
                        <button
                          type="button"
                          onClick={() => setSelectedOrder(order)}
                          title="View order details"
                          aria-label={`View ${order.order_number} details`}
                          className="rounded-lg p-2 text-slate-500 hover:bg-slate-100"
                        >
                          <Eye size={17} />
                        </button>
                        {order.status === "DRAFT" && (
                          <button
                            onClick={() => {
                              if (
                                window.confirm(
                                  `Confirm ${order.order_number}? This deducts stock from the default warehouse.`,
                                )
                              )
                                confirmMutation.mutate(order.id);
                            }}
                            disabled={confirmMutation.isPending}
                            className="rounded-lg p-2 text-emerald-600 hover:bg-emerald-50"
                            title="Confirm order"
                          >
                            <CheckCircle2 size={17} />
                          </button>
                        )}
                        {order.status === "CONFIRMED" && (
                          <button
                            onClick={() => invoiceMutation.mutate({ id: order.id })}
                            disabled={invoiceMutation.isPending}
                            className="rounded-lg p-2 text-brand-600 hover:bg-brand-50"
                            title="Issue invoice"
                          >
                            <FileText size={17} />
                          </button>
                        )}
                        {["DRAFT", "CONFIRMED"].includes(order.status) && (
                          <button
                            onClick={() => {
                              if (window.confirm(`Cancel ${order.order_number}?`)) cancelMutation.mutate(order.id);
                            }}
                            disabled={cancelMutation.isPending}
                            className="rounded-lg px-2 py-1 text-xs font-semibold text-rose-600 hover:bg-rose-50"
                          >
                            Cancel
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
      {selectedOrder && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-slate-950/50 p-4"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) setSelectedOrder(null);
          }}
        >
          <section
            role="dialog"
            aria-modal="true"
            aria-labelledby="order-details-title"
            className="my-6 w-full max-w-3xl rounded-2xl bg-white p-6 shadow-2xl"
          >
            <div className="flex items-start justify-between gap-4">
              <div>
                <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">Sales order details</p>
                <h2 id="order-details-title" className="mt-1 text-xl font-semibold text-slate-950">
                  {selectedOrder.order_number}
                </h2>
                <p className="mt-1 text-sm text-slate-500">
                  Created {new Date(selectedOrder.created_at).toLocaleString()}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setSelectedOrder(null)}
                aria-label="Close order details"
                className="rounded-lg p-2 text-slate-400 hover:bg-slate-100"
              >
                <X size={18} />
              </button>
            </div>
            <div className="mt-5 grid gap-3 sm:grid-cols-3">
              <article className="rounded-xl bg-slate-50 p-4">
                <p className="text-xs text-slate-500">Customer</p>
                <p className="mt-1 font-semibold text-slate-900">
                  {customerById.get(selectedOrder.customer_id)?.name ?? `Customer #${selectedOrder.customer_id}`}
                </p>
                <p className="mt-1 break-all text-xs text-slate-500">
                  {customerById.get(selectedOrder.customer_id)?.email || "No email available"}
                </p>
              </article>
              <article className="rounded-xl bg-slate-50 p-4">
                <p className="text-xs text-slate-500">Status</p>
                <p className="mt-1 font-semibold text-slate-900">{selectedOrder.status.replaceAll("_", " ")}</p>
              </article>
              <article className="rounded-xl bg-slate-50 p-4">
                <p className="text-xs text-slate-500">Order reference</p>
                <p className="mt-1 font-semibold text-slate-900">#{selectedOrder.id}</p>
              </article>
            </div>
            <div className="mt-4 flex flex-col gap-2 rounded-xl border border-blue-100 bg-blue-50 p-4 text-sm text-blue-900 sm:flex-row sm:items-center sm:justify-between">
              <p>
                <strong>Need a PDF?</strong> A sales order is not an invoice. Issue an invoice after the order is
                confirmed, then download its PDF from Invoices &amp; Payments.
              </p>
              <Link to="/payments" className="shrink-0 font-semibold text-blue-700 underline underline-offset-2">
                Open invoices
              </Link>
            </div>
            <div className="mt-6">
              <h3 className="font-semibold text-slate-900">Order items</h3>
              <div className="mt-3 overflow-x-auto rounded-xl border border-slate-100">
                <table className="w-full min-w-[520px] text-left text-sm">
                  <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                    <tr>
                      <th className="px-4 py-3">Product</th>
                      <th className="px-4 py-3 text-right">Quantity</th>
                      <th className="px-4 py-3 text-right">Unit price</th>
                      <th className="px-4 py-3 text-right">Subtotal</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {selectedOrder.items.map((item) => {
                      const product = productById.get(item.product_id);
                      return (
                        <tr key={item.id}>
                          <td className="px-4 py-3">
                            <p className="font-medium text-slate-800">
                              {product?.name ?? `Product #${item.product_id}`}
                            </p>
                            <p className="text-xs text-slate-400">{product?.sku ?? "Product reference"}</p>
                          </td>
                          <td className="px-4 py-3 text-right tabular-nums">
                            {Number(item.quantity).toLocaleString()}
                          </td>
                          <td className="px-4 py-3 text-right tabular-nums">
                            {Number(item.unit_price).toLocaleString(undefined, { style: "currency", currency: "MAD" })}
                          </td>
                          <td className="px-4 py-3 text-right font-medium tabular-nums">
                            {Number(item.subtotal).toLocaleString(undefined, { style: "currency", currency: "MAD" })}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
            <div className="mt-5 ml-auto max-w-xs space-y-2 rounded-xl bg-slate-50 p-4 text-sm">
              <div className="flex justify-between text-slate-600">
                <span>Subtotal</span>
                <span>
                  {Number(selectedOrder.subtotal).toLocaleString(undefined, { style: "currency", currency: "MAD" })}
                </span>
              </div>
              <div className="flex justify-between text-slate-600">
                <span>Discount</span>
                <span>
                  −{Number(selectedOrder.discount).toLocaleString(undefined, { style: "currency", currency: "MAD" })}
                </span>
              </div>
              <div className="flex justify-between border-t border-slate-200 pt-2 text-base font-semibold text-slate-950">
                <span>Total</span>
                <span>
                  {Number(selectedOrder.total).toLocaleString(undefined, { style: "currency", currency: "MAD" })}
                </span>
              </div>
            </div>
            {selectedOrder.notes && (
              <div className="mt-4 rounded-xl border border-slate-100 p-4">
                <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Notes</p>
                <p className="mt-1 whitespace-pre-wrap text-sm text-slate-700">{selectedOrder.notes}</p>
              </div>
            )}
            <div className="mt-6 flex flex-wrap justify-end gap-2 border-t border-slate-100 pt-4">
              <button type="button" onClick={() => setSelectedOrder(null)} className="btn-secondary">
                Close
              </button>
              {selectedOrder.status === "CONFIRMED" && (
                <button
                  type="button"
                  onClick={() => {
                    invoiceMutation.mutate({ id: selectedOrder.id });
                    setSelectedOrder(null);
                  }}
                  disabled={invoiceMutation.isPending}
                  className="btn-primary"
                >
                  <FileText size={16} /> Create invoice
                </button>
              )}
              {selectedOrder.status === "DRAFT" && (
                <button
                  type="button"
                  onClick={() => {
                    if (
                      window.confirm(
                        `Confirm ${selectedOrder.order_number}? This deducts stock from the default warehouse.`,
                      )
                    ) {
                      confirmMutation.mutate(selectedOrder.id);
                      setSelectedOrder(null);
                    }
                  }}
                  disabled={confirmMutation.isPending}
                  className="btn-primary"
                >
                  <CheckCircle2 size={16} /> Confirm order
                </button>
              )}
            </div>
          </section>
        </div>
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
            aria-labelledby="order-title"
            className="my-6 w-full max-w-2xl rounded-2xl bg-white p-6 shadow-2xl"
          >
            <div className="flex items-start justify-between">
              <div>
                <h2 id="order-title" className="text-lg font-semibold text-slate-950">
                  Create sales order
                </h2>
                <p className="mt-1 text-sm text-slate-500">
                  The backend validates customer/product ownership and calculates totals.
                </p>
              </div>
              <button
                onClick={() => setIsOpen(false)}
                aria-label="Close"
                className="rounded-lg p-2 text-slate-400 hover:bg-slate-100"
              >
                <X size={18} />
              </button>
            </div>
            <form onSubmit={submit} className="mt-5 space-y-4">
              <div className="grid gap-4 sm:grid-cols-2">
                <label className="block text-sm font-medium text-slate-700">
                  Customer
                  <select
                    required
                    value={customerId}
                    onChange={(e) => setCustomerId(e.target.value)}
                    className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5"
                  >
                    <option value="">Select customer</option>
                    {customers
                      .filter((c) => c.is_active)
                      .map((c) => (
                        <option key={c.id} value={c.id}>
                          {c.name}
                        </option>
                      ))}
                  </select>
                </label>
                <label className="block text-sm font-medium text-slate-700">
                  Order number
                  <input
                    required
                    value={orderNumber}
                    onChange={(e) => setOrderNumber(e.target.value)}
                    className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5"
                  />
                </label>
              </div>
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-semibold text-slate-800">Order items</h3>
                  <button
                    type="button"
                    onClick={() => setLines((current) => [...current, { ...blankLine }])}
                    className="text-xs font-semibold text-brand-600"
                  >
                    + Add line
                  </button>
                </div>
                {lines.map((line, index) => (
                  <div
                    key={index}
                    className="grid gap-2 rounded-xl border border-slate-100 p-3 sm:grid-cols-[1fr_100px_130px_auto]"
                  >
                    <select
                      required
                      aria-label="Product"
                      value={line.product_id}
                      onChange={(e) =>
                        setLines((current) =>
                          current.map((v, i) =>
                            i === index
                              ? {
                                  ...v,
                                  product_id: e.target.value,
                                  unit_price: productById.get(Number(e.target.value))?.selling_price ?? v.unit_price,
                                }
                              : v,
                          ),
                        )
                      }
                      className="min-w-0 rounded-lg border border-slate-200 px-2 py-2 text-sm"
                    >
                      <option value="">Select product</option>
                      {products.map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.name} · {p.sku}
                        </option>
                      ))}
                    </select>
                    <input
                      aria-label="Quantity"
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
                      placeholder="Qty"
                    />
                    <input
                      aria-label="Unit price"
                      type="number"
                      min="0"
                      step="0.01"
                      value={line.unit_price}
                      onChange={(e) =>
                        setLines((current) =>
                          current.map((v, i) => (i === index ? { ...v, unit_price: e.target.value } : v)),
                        )
                      }
                      className="rounded-lg border border-slate-200 px-2 py-2 text-sm"
                      placeholder="Unit price"
                    />
                    <button
                      type="button"
                      disabled={lines.length === 1}
                      onClick={() => setLines((current) => current.filter((_, i) => i !== index))}
                      aria-label="Remove line"
                      className="rounded-lg px-2 text-slate-400 hover:bg-rose-50 hover:text-rose-600 disabled:opacity-30"
                    >
                      <X size={16} />
                    </button>
                  </div>
                ))}
              </div>
              <div className="grid gap-4 sm:grid-cols-2">
                <label className="block text-sm font-medium text-slate-700">
                  Discount (MAD)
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
                  Notes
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
                  Cancel
                </button>
                <button type="submit" disabled={createMutation.isPending} className="btn-primary disabled:opacity-60">
                  {createMutation.isPending ? "Creating…" : "Create draft order"}
                </button>
              </div>
            </form>
          </section>
        </div>
      )}
    </div>
  );
}
