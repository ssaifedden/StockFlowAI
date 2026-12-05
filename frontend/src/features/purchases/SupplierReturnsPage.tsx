import { useMemo, useState } from "react";
import type { FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Plus, RefreshCw, X } from "lucide-react";
import { erpApi } from "../../lib/erpApi";
import { queryKeys } from "../../lib/queryKeys";
import { apiErrorMessage as errorMessage } from "../../lib/errors";

interface PurchaseOrder {
  id: number;
  order_number: string;
  status: string;
}
interface ReceiptItem {
  goods_receipt_item_id: number;
  product_id: number;
  product_name: string;
  quantity: string;
}
interface GoodsReceipt {
  id: number;
  warehouse_id: number;
  status: string;
  received_at: string;
  items: ReceiptItem[];
}
interface SupplierReturnItem {
  goods_receipt_item_id: number;
  product_name: string;
  quantity: string;
}
interface SupplierReturn {
  id: number;
  order_id: number;
  return_number: string;
  warehouse_id: number;
  reason: string;
  status: string;
  created_at: string;
  items: SupplierReturnItem[];
}

function localDateStamp() {
  const now = new Date();
  return [now.getFullYear(), String(now.getMonth() + 1).padStart(2, "0"), String(now.getDate()).padStart(2, "0")].join(
    "",
  );
}

export default function SupplierReturnsPage() {
  const client = useQueryClient();
  const [selectedOrderId, setSelectedOrderId] = useState<number | null>(null);
  const [showCreate, setShowCreate] = useState(false);
  const [returnNumber, setReturnNumber] = useState("");
  const [reason, setReason] = useState("");
  const [selectedReceiptId, setSelectedReceiptId] = useState("");
  const [quantities, setQuantities] = useState<Record<number, string>>({});
  const [formError, setFormError] = useState("");

  const ordersQuery = useQuery({
    queryKey: queryKeys.purchases.orders({ status: "returnable" }),
    queryFn: () => erpApi.purchases.orders.list<PurchaseOrder[]>(),
  });
  const returnsQuery = useQuery({
    queryKey: queryKeys.purchases.supplierReturns(),
    queryFn: async () => {
      const orders = ordersQuery.data ?? [];
      const groups = await Promise.all(
        orders.map(async (order) => ({
          order,
          returns: await erpApi.purchases.orders.listReturns<SupplierReturn[]>(order.id),
        })),
      );
      return groups.flatMap(({ order, returns }) =>
        returns.map((item) => ({ ...item, order_number: order.order_number })),
      );
    },
    enabled: Boolean(ordersQuery.data),
  });
  const receiptsQuery = useQuery({
    queryKey: queryKeys.purchases.receipts(selectedOrderId!),
    queryFn: () => erpApi.purchases.orders.receipts<GoodsReceipt[]>(selectedOrderId!),
    enabled: selectedOrderId !== null,
  });

  const receipts = (receiptsQuery.data ?? []).filter((receipt) => receipt.status === "COMPLETED");
  const selectedReceipt = receipts.find((receipt) => String(receipt.id) === selectedReceiptId) ?? null;
  const eligibleItems = useMemo(() => selectedReceipt?.items ?? [], [selectedReceipt]);
  const createMutation = useMutation({
    mutationFn: () =>
      erpApi.purchases.orders.createReturn<SupplierReturn, Record<string, unknown>>(selectedOrderId!, {
        return_number: returnNumber.trim(),
        warehouse_id: selectedReceipt!.warehouse_id,
        reason: reason.trim(),
        idempotency_key: `SR-${crypto.randomUUID()}`,
        items: eligibleItems
          .filter((item) => Number(quantities[item.goods_receipt_item_id] ?? 0) > 0)
          .map((item) => ({
            goods_receipt_item_id: item.goods_receipt_item_id,
            quantity: quantities[item.goods_receipt_item_id],
          })),
      }),
    onSuccess: async () => {
      await Promise.all([
        client.invalidateQueries({ queryKey: queryKeys.purchases.supplierReturns() }),
        client.invalidateQueries({ queryKey: queryKeys.reports.all }),
      ]);
      setShowCreate(false);
      setReason("");
      setQuantities({});
      setSelectedReceiptId("");
      setFormError("");
    },
    onError: (error) => setFormError(errorMessage(error)),
  });
  const approveMutation = useMutation({
    mutationFn: ({ orderId, returnId }: { orderId: number; returnId: number }) =>
      erpApi.purchases.orders.approveReturn<SupplierReturn>(orderId, returnId),
    onSuccess: async () => {
      await Promise.all([
        client.invalidateQueries({ queryKey: queryKeys.purchases.supplierReturns() }),
        client.invalidateQueries({ queryKey: queryKeys.inventory.all }),
        client.invalidateQueries({ queryKey: queryKeys.reports.all }),
      ]);
    },
  });
  const cancelMutation = useMutation({
    mutationFn: ({ orderId, returnId }: { orderId: number; returnId: number }) =>
      erpApi.purchases.orders.cancelReturn<SupplierReturn>(orderId, returnId),
    onSuccess: () => client.invalidateQueries({ queryKey: queryKeys.purchases.supplierReturns() }),
  });

  function openCreate(orderId: number) {
    setSelectedOrderId(orderId);
    setReturnNumber(`SR-${localDateStamp()}-${String(Date.now()).slice(-5)}`);
    setReason("");
    setSelectedReceiptId("");
    setQuantities({});
    setFormError("");
    setShowCreate(true);
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFormError("");
    if (!selectedReceipt) return setFormError("Select a completed goods receipt.");
    if (!reason.trim()) return setFormError("A return reason is required.");
    if (!eligibleItems.some((item) => Number(quantities[item.goods_receipt_item_id] ?? 0) > 0))
      return setFormError("Enter a quantity for at least one received item.");
    const invalid = eligibleItems.some((item) => {
      const value = Number(quantities[item.goods_receipt_item_id] ?? 0);
      return !Number.isFinite(value) || value < 0 || value > Number(item.quantity);
    });
    if (invalid)
      return setFormError(
        "Return quantities must be positive and cannot exceed the received quantity. Previously returned quantities are validated by the server.",
      );
    createMutation.mutate();
  }

  const orders = ordersQuery.data ?? [];
  const allReturns = returnsQuery.data ?? [];

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
        <div>
          <p className="text-sm font-medium text-slate-500">Procurement</p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-slate-950">Supplier returns</h1>
          <p className="mt-1 text-sm text-slate-500">
            Request returns against completed goods receipts. Stock is deducted only after approval.
          </p>
        </div>
        <button
          type="button"
          onClick={() => {
            void ordersQuery.refetch();
            void returnsQuery.refetch();
          }}
          className="btn-secondary"
        >
          <RefreshCw size={16} /> Refresh
        </button>
      </div>
      {(ordersQuery.isError || returnsQuery.isError || approveMutation.isError || cancelMutation.isError) && (
        <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
          {errorMessage(ordersQuery.error ?? returnsQuery.error ?? approveMutation.error ?? cancelMutation.error)}
        </div>
      )}
      <section className="grid gap-4 sm:grid-cols-3">
        <article className="card p-5">
          <p className="text-sm text-slate-500">Return requests</p>
          <p className="mt-2 text-2xl font-semibold">{allReturns.length}</p>
        </article>
        <article className="card p-5">
          <p className="text-sm text-slate-500">Awaiting approval</p>
          <p className="mt-2 text-2xl font-semibold text-amber-600">
            {allReturns.filter((item) => item.status === "PENDING_APPROVAL").length}
          </p>
        </article>
        <article className="card p-5">
          <p className="text-sm text-slate-500">Completed</p>
          <p className="mt-2 text-2xl font-semibold text-emerald-600">
            {allReturns.filter((item) => item.status === "COMPLETED").length}
          </p>
        </article>
      </section>
      <section className="card overflow-hidden">
        <div className="border-b border-slate-100 p-5">
          <h2 className="font-semibold text-slate-900">Purchase orders eligible for returns</h2>
          <p className="mt-1 text-sm text-slate-500">Select an order with completed receipts to start a return.</p>
        </div>
        {ordersQuery.isLoading ? (
          <p role="status" className="p-8 text-center text-sm text-slate-500">
            Loading purchase orders…
          </p>
        ) : orders.length === 0 ? (
          <p className="p-8 text-center text-sm text-slate-500">No purchase orders found.</p>
        ) : (
          <div className="divide-y divide-slate-100">
            {orders
              .filter((order) => ["PARTIALLY_RECEIVED", "RECEIVED"].includes(order.status))
              .map((order) => (
                <div key={order.id} className="flex flex-wrap items-center justify-between gap-3 p-4">
                  <div>
                    <p className="font-semibold text-slate-800">{order.order_number}</p>
                    <p className="mt-1 text-xs text-slate-500">{order.status.replaceAll("_", " ")}</p>
                  </div>
                  <button type="button" onClick={() => openCreate(order.id)} className="btn-secondary">
                    <Plus size={15} /> Create return
                  </button>
                </div>
              ))}
          </div>
        )}
      </section>
      <section className="card overflow-hidden">
        <div className="border-b border-slate-100 p-5">
          <h2 className="font-semibold text-slate-900">Return register</h2>
          <p className="mt-1 text-sm text-slate-500">Approval removes returned quantities from the source warehouse.</p>
        </div>
        {returnsQuery.isLoading ? (
          <p role="status" className="p-8 text-center text-sm text-slate-500">
            Loading returns…
          </p>
        ) : allReturns.length === 0 ? (
          <p className="p-8 text-center text-sm text-slate-500">No supplier returns recorded yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[760px] text-left text-sm">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-5 py-3">Return</th>
                  <th className="px-3 py-3">Purchase order</th>
                  <th className="px-3 py-3">Items</th>
                  <th className="px-3 py-3">Reason</th>
                  <th className="px-3 py-3">Status</th>
                  <th className="px-5 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {allReturns.map((item) => (
                  <tr key={item.id}>
                    <td className="px-5 py-4 font-semibold">{item.return_number}</td>
                    <td className="px-3 py-4">{item.order_number}</td>
                    <td className="px-3 py-4">
                      {item.items.map((line) => `${line.product_name} × ${line.quantity}`).join(", ")}
                    </td>
                    <td className="px-3 py-4">{item.reason}</td>
                    <td className="px-3 py-4">
                      <span className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-semibold">
                        {item.status.replaceAll("_", " ")}
                      </span>
                    </td>
                    <td className="px-5 py-4">
                      <div className="flex justify-end gap-2">
                        {item.status === "PENDING_APPROVAL" && (
                          <>
                            <button
                              type="button"
                              onClick={() => approveMutation.mutate({ orderId: item.order_id, returnId: item.id })}
                              disabled={approveMutation.isPending}
                              title="Approve return"
                              className="rounded-lg p-2 text-emerald-600 hover:bg-emerald-50"
                            >
                              <Check size={17} />
                            </button>
                            <button
                              type="button"
                              onClick={() => {
                                if (window.confirm(`Cancel ${item.return_number}?`))
                                  cancelMutation.mutate({ orderId: item.order_id, returnId: item.id });
                              }}
                              disabled={cancelMutation.isPending}
                              title="Cancel return"
                              className="rounded-lg p-2 text-rose-600 hover:bg-rose-50"
                            >
                              <X size={17} />
                            </button>
                          </>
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
      {showCreate && (
        <div className="fixed inset-0 z-40 flex items-center justify-center overflow-y-auto bg-slate-950/40 p-4">
          <section
            role="dialog"
            aria-modal="true"
            aria-labelledby="return-title"
            className="my-6 w-full max-w-xl rounded-2xl bg-white p-6 shadow-2xl"
          >
            <div className="flex items-start justify-between">
              <div>
                <h2 id="return-title" className="text-lg font-semibold text-slate-950">
                  Create supplier return
                </h2>
                <p className="mt-1 text-sm text-slate-500">Choose a completed receipt and the quantities to return.</p>
              </div>
              <button
                type="button"
                aria-label="Close"
                onClick={() => setShowCreate(false)}
                className="rounded-lg p-2 text-slate-400 hover:bg-slate-100"
              >
                <X size={18} />
              </button>
            </div>
            <form onSubmit={submit} className="mt-5 space-y-4">
              <label className="block text-sm font-medium text-slate-700">
                Return number
                <input
                  required
                  value={returnNumber}
                  onChange={(event) => setReturnNumber(event.target.value)}
                  className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5"
                />
              </label>
              <label className="block text-sm font-medium text-slate-700">
                Completed goods receipt
                <select
                  required
                  value={selectedReceiptId}
                  onChange={(event) => {
                    setSelectedReceiptId(event.target.value);
                    setQuantities({});
                  }}
                  className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5"
                >
                  <option value="">Select receipt</option>
                  {receipts.map((receipt) => (
                    <option key={receipt.id} value={receipt.id}>
                      Receipt #{receipt.id} · {new Date(receipt.received_at).toLocaleDateString()}
                    </option>
                  ))}
                </select>
              </label>
              {receiptsQuery.isLoading && (
                <p role="status" className="text-sm text-slate-500">
                  Loading goods receipts…
                </p>
              )}
              {receiptsQuery.isError && (
                <p role="alert" className="text-sm text-rose-600">
                  {errorMessage(receiptsQuery.error)}
                </p>
              )}
              {selectedReceipt && (
                <div className="space-y-2 rounded-xl border border-slate-100 p-3">
                  <p className="text-sm font-semibold text-slate-800">Received items</p>
                  {eligibleItems.map((item) => (
                    <label
                      key={item.goods_receipt_item_id}
                      className="grid grid-cols-[1fr_110px] items-center gap-3 text-sm"
                    >
                      <span>
                        {item.product_name}
                        <small className="block text-xs text-slate-400">Received: {item.quantity}</small>
                      </span>
                      <input
                        aria-label={`Return quantity for ${item.product_name}`}
                        type="number"
                        min="0"
                        max={item.quantity}
                        step="0.001"
                        value={quantities[item.goods_receipt_item_id] ?? "0"}
                        onChange={(event) =>
                          setQuantities((current) => ({ ...current, [item.goods_receipt_item_id]: event.target.value }))
                        }
                        className="rounded-lg border border-slate-200 px-2 py-2"
                      />
                    </label>
                  ))}
                </div>
              )}
              <label className="block text-sm font-medium text-slate-700">
                Reason
                <textarea
                  required
                  maxLength={500}
                  value={reason}
                  onChange={(event) => setReason(event.target.value)}
                  rows={3}
                  className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5"
                />
              </label>
              {formError && (
                <p role="alert" className="text-sm text-rose-600">
                  {formError}
                </p>
              )}
              <div className="flex justify-end gap-2">
                <button type="button" onClick={() => setShowCreate(false)} className="btn-secondary">
                  Close
                </button>
                <button
                  type="submit"
                  disabled={createMutation.isPending || receiptsQuery.isLoading || !selectedReceipt}
                  className="btn-primary"
                >
                  {createMutation.isPending ? "Submitting…" : "Submit return request"}
                </button>
              </div>
            </form>
          </section>
        </div>
      )}
    </div>
  );
}
