import { useMemo, useState } from "react";
import type { FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowDownToLine, ArrowUpFromLine, RefreshCw, Search, X } from "lucide-react";
import { erpApi } from "../../lib/erpApi";
import { queryKeys } from "../../lib/queryKeys";
import { apiErrorMessage as errorMessage } from "../../lib/errors";

interface Warehouse {
  id: number;
  name: string;
  is_default: boolean;
  is_active: boolean;
}
interface Product {
  id: number;
  name: string;
  sku: string;
  unit: string;
  is_active: boolean;
}
interface Balance {
  id: number;
  warehouse: number;
  product_id: number;
  quantity: string;
  minimum_stock: string;
  updated_at: string;
}
interface Movement {
  id: number;
  warehouse: number;
  product_id: number;
  movement_type: string;
  quantity: string;
  quantity_before: string;
  quantity_after: string;
  reference: string;
  notes: string;
  created_at: string;
}
type MovementForm = { warehouse_id: string; product_id: string; quantity: string; reference: string; notes: string };
const blankForm: MovementForm = { warehouse_id: "", product_id: "", quantity: "1", reference: "", notes: "" };

export default function InventoryPage() {
  const client = useQueryClient();
  const [search, setSearch] = useState("");
  const [warehouseFilter, setWarehouseFilter] = useState("all");
  const [showLowOnly, setShowLowOnly] = useState(false);
  const [movementType, setMovementType] = useState<"IN" | "OUT">("IN");
  const [form, setForm] = useState<MovementForm>(blankForm);
  const [formError, setFormError] = useState("");
  const [isOpen, setIsOpen] = useState(false);

  const warehousesQuery = useQuery({
    queryKey: queryKeys.inventory.warehouses(),
    queryFn: () => erpApi.inventory.warehouses.list<Warehouse[]>(),
  });
  const productsQuery = useQuery({
    queryKey: queryKeys.catalog.products(),
    queryFn: () => erpApi.catalog.products.list<Product[]>(),
  });
  const balancesQuery = useQuery({
    queryKey: queryKeys.inventory.balances(),
    queryFn: () => erpApi.inventory.balances.list<Balance[]>(),
  });
  const lowStockQuery = useQuery({
    queryKey: queryKeys.inventory.lowStock(),
    queryFn: () => erpApi.inventory.balances.lowStock<Balance[]>(),
  });
  const movementsQuery = useQuery({
    queryKey: queryKeys.inventory.movements(),
    queryFn: () => erpApi.inventory.movements.list<Movement[]>(),
  });

  const movementMutation = useMutation({
    mutationFn: (payload: MovementForm) => {
      const body = {
        warehouse_id: Number(payload.warehouse_id),
        product_id: Number(payload.product_id),
        quantity: payload.quantity,
        reference: payload.reference.trim(),
        notes: payload.notes.trim(),
      };
      return movementType === "IN"
        ? erpApi.inventory.movements.stockIn<Movement, typeof body>(body)
        : erpApi.inventory.movements.stockOut<Movement, typeof body>(body);
    },
    onSuccess: async () => {
      await Promise.all([
        client.invalidateQueries({ queryKey: queryKeys.inventory.all }),
        client.invalidateQueries({ queryKey: queryKeys.reports.all }),
      ]);
      setForm(blankForm);
      setFormError("");
      setIsOpen(false);
    },
    onError: (error) => setFormError(errorMessage(error)),
  });

  const warehouses = warehousesQuery.data ?? [];
  const products = (productsQuery.data ?? []).filter((item) => item.is_active);
  const productById = useMemo(() => new Map(products.map((item) => [item.id, item])), [products]);
  const warehouseById = useMemo(() => new Map(warehouses.map((item) => [item.id, item])), [warehouses]);
  const lowIds = new Set((lowStockQuery.data ?? []).map((item) => item.id));
  const balances = (balancesQuery.data ?? [])
    .filter((item) => warehouseFilter === "all" || String(item.warehouse) === warehouseFilter)
    .filter((item) => !showLowOnly || lowIds.has(item.id))
    .filter((item) => {
      const product = productById.get(item.product_id);
      const warehouse = warehouseById.get(item.warehouse);
      const term = search.trim().toLowerCase();
      return (
        !term ||
        [product?.name ?? "", product?.sku ?? "", warehouse?.name ?? ""].some((value) =>
          value.toLowerCase().includes(term),
        )
      );
    });
  const movements = movementsQuery.data ?? [];
  const totalUnits = balances.reduce((sum, item) => sum + Number(item.quantity), 0);
  const lowCount = (lowStockQuery.data ?? []).length;

  function openMovement(type: "IN" | "OUT") {
    setMovementType(type);
    setForm({
      ...blankForm,
      warehouse_id: warehouses[0] ? String(warehouses[0].id) : "",
      product_id: products[0] ? String(products[0].id) : "",
    });
    setFormError("");
    setIsOpen(true);
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFormError("");
    if (!form.warehouse_id || !form.product_id) {
      setFormError("Select a warehouse and product.");
      return;
    }
    if (!Number.isFinite(Number(form.quantity)) || Number(form.quantity) <= 0) {
      setFormError("Quantity must be greater than zero.");
      return;
    }
    movementMutation.mutate(form);
  }

  const isLoading =
    warehousesQuery.isLoading ||
    productsQuery.isLoading ||
    balancesQuery.isLoading ||
    lowStockQuery.isLoading ||
    movementsQuery.isLoading;
  const queryError = [
    warehousesQuery.error,
    productsQuery.error,
    balancesQuery.error,
    lowStockQuery.error,
    movementsQuery.error,
  ].find(Boolean);

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <p className="text-sm font-medium text-slate-500">Stock control</p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-slate-950">Inventory</h1>
          <p className="mt-1 text-sm text-slate-500">Monitor stock levels and record incoming or outgoing movements.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            onClick={() => openMovement("IN")}
            disabled={!warehouses.length || !products.length}
            className="btn-secondary disabled:opacity-50"
          >
            <ArrowDownToLine size={16} /> Stock in
          </button>
          <button
            onClick={() => openMovement("OUT")}
            disabled={!warehouses.length || !products.length}
            className="btn-primary disabled:opacity-50"
          >
            <ArrowUpFromLine size={16} /> Stock out
          </button>
        </div>
      </div>
      <section className="grid gap-4 sm:grid-cols-3">
        <article className="card p-5">
          <p className="text-sm font-medium text-slate-500">Tracked product balances</p>
          <p className="mt-3 text-2xl font-semibold text-slate-950">{balancesQuery.data?.length ?? "—"}</p>
        </article>
        <article className="card p-5">
          <p className="text-sm font-medium text-slate-500">Total units on hand</p>
          <p className="mt-3 text-2xl font-semibold text-slate-950">
            {isLoading ? "—" : totalUnits.toLocaleString(undefined, { maximumFractionDigits: 3 })}
          </p>
        </article>
        <article className="card p-5">
          <p className="text-sm font-medium text-slate-500">Low-stock balances</p>
          <p className="mt-3 text-2xl font-semibold text-amber-600">{isLoading ? "—" : lowCount}</p>
        </article>
      </section>
      {queryError && (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700"
        >
          <span>{errorMessage(queryError)}</span>
          <div className="flex gap-3 text-xs font-semibold">
            <button
              type="button"
              onClick={() => void warehousesQuery.refetch()}
              className="underline underline-offset-2"
            >
              Retry warehouses
            </button>
            <button type="button" onClick={() => void productsQuery.refetch()} className="underline underline-offset-2">
              Retry products
            </button>
            <button type="button" onClick={() => void balancesQuery.refetch()} className="underline underline-offset-2">
              Retry balances
            </button>
            <button type="button" onClick={() => void lowStockQuery.refetch()} className="underline underline-offset-2">
              Retry low stock
            </button>
            <button
              type="button"
              onClick={() => void movementsQuery.refetch()}
              className="underline underline-offset-2"
            >
              Retry movements
            </button>
          </div>
        </div>
      )}
      <section className="card overflow-hidden">
        <div className="flex flex-col gap-3 border-b border-slate-100 p-5 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="font-semibold text-slate-900">Stock balances</h2>
            <p className="mt-1 text-sm text-slate-500">Current quantities by warehouse and product.</p>
          </div>
          <div className="flex flex-wrap gap-2">
            <label className="flex items-center gap-2 rounded-xl border border-slate-200 px-3 py-2">
              <Search size={15} className="text-slate-400" />
              <input
                aria-label="Search inventory"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Product or SKU"
                className="w-36 text-sm outline-none"
              />
            </label>
            <select
              aria-label="Filter warehouse"
              value={warehouseFilter}
              onChange={(e) => setWarehouseFilter(e.target.value)}
              className="rounded-xl border border-slate-200 px-3 py-2 text-sm"
            >
              <option value="all">All warehouses</option>
              {warehouses.map((w) => (
                <option key={w.id} value={w.id}>
                  {w.name}
                </option>
              ))}
            </select>
            <label className="flex items-center gap-2 rounded-xl border border-slate-200 px-3 py-2 text-sm">
              <input type="checkbox" checked={showLowOnly} onChange={(e) => setShowLowOnly(e.target.checked)} /> Low
              stock only
            </label>
            <button
              aria-label="Refresh inventory"
              onClick={() => void client.invalidateQueries({ queryKey: queryKeys.inventory.all })}
              className="rounded-xl border border-slate-200 p-2 text-slate-500 hover:bg-slate-50"
            >
              <RefreshCw size={16} />
            </button>
          </div>
        </div>
        {isLoading ? (
          <div className="p-10 text-center text-sm text-slate-500">Loading inventory…</div>
        ) : balances.length === 0 ? (
          <div className="p-10 text-center">
            <p className="font-medium text-slate-700">No stock balances found</p>
            <p className="mt-1 text-sm text-slate-500">Record a stock-in movement to create the first balance.</p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[680px] text-left text-sm">
              <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-5 py-3">Product</th>
                  <th className="px-5 py-3">SKU</th>
                  <th className="px-5 py-3">Warehouse</th>
                  <th className="px-5 py-3">On hand</th>
                  <th className="px-5 py-3">Minimum</th>
                  <th className="px-5 py-3">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {balances.map((balance) => {
                  const product = productById.get(balance.product_id);
                  const low = lowIds.has(balance.id);
                  return (
                    <tr key={balance.id} className="hover:bg-slate-50/70">
                      <td className="px-5 py-4 font-medium text-slate-800">
                        {product?.name ?? `Product #${balance.product_id}`}
                      </td>
                      <td className="px-5 py-4 text-slate-500">{product?.sku ?? "—"}</td>
                      <td className="px-5 py-4 text-slate-600">
                        {warehouseById.get(balance.warehouse)?.name ?? `Warehouse #${balance.warehouse}`}
                      </td>
                      <td className="px-5 py-4 font-semibold text-slate-800">
                        {Number(balance.quantity).toLocaleString(undefined, { maximumFractionDigits: 3 })}{" "}
                        {product?.unit ?? ""}
                      </td>
                      <td className="px-5 py-4 text-slate-500">
                        {Number(balance.minimum_stock).toLocaleString(undefined, { maximumFractionDigits: 3 })}
                      </td>
                      <td className="px-5 py-4">
                        <span
                          className={`rounded-full px-2.5 py-1 text-xs font-semibold ${low ? "bg-amber-50 text-amber-700" : "bg-emerald-50 text-emerald-700"}`}
                        >
                          {low ? "Low stock" : "Healthy"}
                        </span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>
      <section className="card overflow-hidden">
        <div className="border-b border-slate-100 px-5 py-4">
          <h2 className="font-semibold text-slate-900">Recent stock movements</h2>
          <p className="mt-1 text-sm text-slate-500">Latest inventory transactions recorded by your team.</p>
        </div>
        {movementsQuery.isLoading ? (
          <div className="p-8 text-sm text-slate-500">Loading movements…</div>
        ) : movements.length === 0 ? (
          <div className="p-8 text-center text-sm text-slate-500">No stock movements yet.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[680px] text-left text-sm">
              <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-5 py-3">Date</th>
                  <th className="px-5 py-3">Product</th>
                  <th className="px-5 py-3">Warehouse</th>
                  <th className="px-5 py-3">Type</th>
                  <th className="px-5 py-3">Quantity</th>
                  <th className="px-5 py-3">Reference</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {movements.slice(0, 10).map((movement) => (
                  <tr key={movement.id}>
                    <td className="px-5 py-4 text-slate-500">{new Date(movement.created_at).toLocaleString()}</td>
                    <td className="px-5 py-4 font-medium">
                      {productById.get(movement.product_id)?.name ?? `Product #${movement.product_id}`}
                    </td>
                    <td className="px-5 py-4 text-slate-600">
                      {warehouseById.get(movement.warehouse)?.name ?? `#${movement.warehouse}`}
                    </td>
                    <td className="px-5 py-4">
                      <span
                        className={`rounded-full px-2.5 py-1 text-xs font-semibold ${movement.movement_type === "IN" ? "bg-emerald-50 text-emerald-700" : "bg-rose-50 text-rose-700"}`}
                      >
                        {movement.movement_type}
                      </span>
                    </td>
                    <td className="px-5 py-4 font-semibold">
                      {Number(movement.quantity).toLocaleString(undefined, { maximumFractionDigits: 3 })}
                    </td>
                    <td className="px-5 py-4 text-slate-500">{movement.reference || "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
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
            aria-labelledby="movement-title"
            className="w-full max-w-xl rounded-2xl bg-white p-6 shadow-2xl"
          >
            <div className="flex items-start justify-between">
              <div>
                <h2 id="movement-title" className="text-lg font-semibold text-slate-950">
                  Record stock {movementType === "IN" ? "in" : "out"}
                </h2>
                <p className="mt-1 text-sm text-slate-500">
                  This operation updates the stock balance and creates an audit movement.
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
              <label className="block text-sm font-medium text-slate-700">
                Warehouse
                <select
                  required
                  value={form.warehouse_id}
                  onChange={(e) => setForm({ ...form, warehouse_id: e.target.value })}
                  className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5"
                >
                  <option value="">Select warehouse</option>
                  {warehouses.map((w) => (
                    <option key={w.id} value={w.id}>
                      {w.name}
                    </option>
                  ))}
                </select>
              </label>
              <label className="block text-sm font-medium text-slate-700">
                Product
                <select
                  required
                  value={form.product_id}
                  onChange={(e) => setForm({ ...form, product_id: e.target.value })}
                  className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5"
                >
                  <option value="">Select product</option>
                  {products.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name} · {p.sku}
                    </option>
                  ))}
                </select>
              </label>
              <label className="block text-sm font-medium text-slate-700">
                Quantity
                <input
                  required
                  type="number"
                  min="0.001"
                  step="0.001"
                  value={form.quantity}
                  onChange={(e) => setForm({ ...form, quantity: e.target.value })}
                  className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5"
                />
              </label>
              <label className="block text-sm font-medium text-slate-700">
                Reference <span className="font-normal text-slate-400">(optional)</span>
                <input
                  maxLength={100}
                  value={form.reference}
                  onChange={(e) => setForm({ ...form, reference: e.target.value })}
                  className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5"
                />
              </label>
              <label className="block text-sm font-medium text-slate-700">
                Notes{" "}
                <textarea
                  rows={2}
                  value={form.notes}
                  onChange={(e) => setForm({ ...form, notes: e.target.value })}
                  className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5"
                />
              </label>
              {formError && (
                <p role="alert" className="rounded-lg bg-rose-50 p-3 text-sm text-rose-700">
                  {formError}
                </p>
              )}
              <div className="flex justify-end gap-3 border-t border-slate-100 pt-4">
                <button type="button" onClick={() => setIsOpen(false)} className="btn-secondary">
                  Cancel
                </button>
                <button type="submit" disabled={movementMutation.isPending} className="btn-primary disabled:opacity-60">
                  {movementMutation.isPending ? "Saving…" : `Confirm stock ${movementType === "IN" ? "in" : "out"}`}
                </button>
              </div>
            </form>
          </section>
        </div>
      )}
    </div>
  );
}
