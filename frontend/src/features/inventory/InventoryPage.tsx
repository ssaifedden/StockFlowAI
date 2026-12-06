import { useMemo, useState } from "react";
import type { FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowDownToLine, ArrowUpFromLine, RefreshCw, Search, X } from "lucide-react";
import { erpApi } from "../../lib/erpApi";
import { queryKeys } from "../../lib/queryKeys";
import { apiErrorMessage as errorMessage } from "../../lib/errors";
import { formatDateTime, formatNumber } from "../../lib/format";
import { useLanguage } from "../../lib/i18n";
import type { MessageKey } from "../../lib/i18n";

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
const knownMovementTypes = new Set(["IN", "OUT", "ADJUSTMENT"]);

export default function InventoryPage() {
  const client = useQueryClient();
  const { t } = useLanguage();
  const movementLabel = (type: string) =>
    knownMovementTypes.has(type) ? t(`inventory.movementType.${type}` as MessageKey) : type;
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
      setFormError(t("inventory.error.selectBoth"));
      return;
    }
    if (!Number.isFinite(Number(form.quantity)) || Number(form.quantity) <= 0) {
      setFormError(t("inventory.error.quantity"));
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
          <p className="text-sm font-medium text-slate-500">{t("inventory.kicker")}</p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-slate-950">{t("inventory.title")}</h1>
          <p className="mt-1 text-sm text-slate-500">{t("inventory.subtitle")}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            onClick={() => openMovement("IN")}
            disabled={!warehouses.length || !products.length}
            className="btn-secondary disabled:opacity-50"
          >
            <ArrowDownToLine size={16} /> {t("inventory.stockIn")}
          </button>
          <button
            onClick={() => openMovement("OUT")}
            disabled={!warehouses.length || !products.length}
            className="btn-primary disabled:opacity-50"
          >
            <ArrowUpFromLine size={16} /> {t("inventory.stockOut")}
          </button>
        </div>
      </div>
      <section className="grid gap-4 sm:grid-cols-3">
        <article className="card p-5">
          <p className="text-sm font-medium text-slate-500">{t("inventory.trackedBalances")}</p>
          <p className="mt-3 text-2xl font-semibold text-slate-950">{balancesQuery.data?.length ?? "—"}</p>
        </article>
        <article className="card p-5">
          <p className="text-sm font-medium text-slate-500">{t("inventory.totalUnits")}</p>
          <p className="mt-3 text-2xl font-semibold text-slate-950">{isLoading ? "—" : formatNumber(totalUnits)}</p>
        </article>
        <article className="card p-5">
          <p className="text-sm font-medium text-slate-500">{t("inventory.lowBalances")}</p>
          <p className="mt-3 text-2xl font-semibold text-amber-600">{isLoading ? "—" : formatNumber(lowCount)}</p>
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
              {t("inventory.retryWarehouses")}
            </button>
            <button type="button" onClick={() => void productsQuery.refetch()} className="underline underline-offset-2">
              {t("inventory.retryProducts")}
            </button>
            <button type="button" onClick={() => void balancesQuery.refetch()} className="underline underline-offset-2">
              {t("inventory.retryBalances")}
            </button>
            <button type="button" onClick={() => void lowStockQuery.refetch()} className="underline underline-offset-2">
              {t("inventory.retryLowStock")}
            </button>
            <button
              type="button"
              onClick={() => void movementsQuery.refetch()}
              className="underline underline-offset-2"
            >
              {t("inventory.retryMovements")}
            </button>
          </div>
        </div>
      )}
      <section className="card overflow-hidden">
        <div className="flex flex-col gap-3 border-b border-slate-100 p-5 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="font-semibold text-slate-900">{t("inventory.balancesTitle")}</h2>
            <p className="mt-1 text-sm text-slate-500">{t("inventory.balancesSubtitle")}</p>
          </div>
          <div className="flex flex-wrap gap-2">
            <label className="flex items-center gap-2 rounded-xl border border-slate-200 px-3 py-2">
              <Search size={15} className="text-slate-400" />
              <input
                aria-label={t("inventory.searchLabel")}
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder={t("inventory.searchPlaceholder")}
                className="w-36 text-sm outline-none"
              />
            </label>
            <select
              aria-label={t("inventory.filterWarehouse")}
              value={warehouseFilter}
              onChange={(e) => setWarehouseFilter(e.target.value)}
              className="rounded-xl border border-slate-200 px-3 py-2 text-sm"
            >
              <option value="all">{t("inventory.allWarehouses")}</option>
              {warehouses.map((w) => (
                <option key={w.id} value={w.id}>
                  {w.name}
                </option>
              ))}
            </select>
            <label className="flex items-center gap-2 rounded-xl border border-slate-200 px-3 py-2 text-sm">
              <input type="checkbox" checked={showLowOnly} onChange={(e) => setShowLowOnly(e.target.checked)} />{" "}
              {t("inventory.lowOnly")}
            </label>
            <button
              aria-label={t("inventory.refreshLabel")}
              onClick={() => void client.invalidateQueries({ queryKey: queryKeys.inventory.all })}
              className="rounded-xl border border-slate-200 p-2 text-slate-500 hover:bg-slate-50"
            >
              <RefreshCw size={16} />
            </button>
          </div>
        </div>
        {isLoading ? (
          <div className="p-10 text-center text-sm text-slate-500">{t("inventory.loading")}</div>
        ) : balances.length === 0 ? (
          <div className="p-10 text-center">
            <p className="font-medium text-slate-700">{t("inventory.emptyTitle")}</p>
            <p className="mt-1 text-sm text-slate-500">{t("inventory.emptyHint")}</p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[680px] text-start text-sm">
              <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-5 py-3">{t("inventory.col.product")}</th>
                  <th className="px-5 py-3">{t("inventory.col.sku")}</th>
                  <th className="px-5 py-3">{t("inventory.col.warehouse")}</th>
                  <th className="px-5 py-3">{t("inventory.col.onHand")}</th>
                  <th className="px-5 py-3">{t("inventory.col.minimum")}</th>
                  <th className="px-5 py-3">{t("inventory.col.status")}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {balances.map((balance) => {
                  const product = productById.get(balance.product_id);
                  const low = lowIds.has(balance.id);
                  return (
                    <tr key={balance.id} className="hover:bg-slate-50/70">
                      <td className="px-5 py-4 font-medium text-slate-800">
                        {product?.name ?? t("inventory.productFallback", { id: balance.product_id })}
                      </td>
                      <td className="px-5 py-4 text-slate-500">{product?.sku ?? "—"}</td>
                      <td className="px-5 py-4 text-slate-600">
                        {warehouseById.get(balance.warehouse)?.name ??
                          t("inventory.warehouseFallback", { id: balance.warehouse })}
                      </td>
                      <td className="px-5 py-4 font-semibold text-slate-800">
                        {formatNumber(balance.quantity)} {product?.unit ?? ""}
                      </td>
                      <td className="px-5 py-4 text-slate-500">{formatNumber(balance.minimum_stock)}</td>
                      <td className="px-5 py-4">
                        <span
                          className={`rounded-full px-2.5 py-1 text-xs font-semibold ${low ? "bg-amber-50 text-amber-700" : "bg-emerald-50 text-emerald-700"}`}
                        >
                          {low ? t("inventory.status.low") : t("inventory.status.healthy")}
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
          <h2 className="font-semibold text-slate-900">{t("inventory.movementsTitle")}</h2>
          <p className="mt-1 text-sm text-slate-500">{t("inventory.movementsSubtitle")}</p>
        </div>
        {movementsQuery.isLoading ? (
          <div className="p-8 text-sm text-slate-500">{t("inventory.loadingMovements")}</div>
        ) : movements.length === 0 ? (
          <div className="p-8 text-center text-sm text-slate-500">{t("inventory.noMovements")}</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[680px] text-start text-sm">
              <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-5 py-3">{t("inventory.col.date")}</th>
                  <th className="px-5 py-3">{t("inventory.col.product")}</th>
                  <th className="px-5 py-3">{t("inventory.col.warehouse")}</th>
                  <th className="px-5 py-3">{t("inventory.col.type")}</th>
                  <th className="px-5 py-3">{t("inventory.col.quantity")}</th>
                  <th className="px-5 py-3">{t("inventory.col.reference")}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {movements.slice(0, 10).map((movement) => (
                  <tr key={movement.id}>
                    <td className="px-5 py-4 text-slate-500">{formatDateTime(movement.created_at)}</td>
                    <td className="px-5 py-4 font-medium">
                      {productById.get(movement.product_id)?.name ??
                        t("inventory.productFallback", { id: movement.product_id })}
                    </td>
                    <td className="px-5 py-4 text-slate-600">
                      {warehouseById.get(movement.warehouse)?.name ?? `#${movement.warehouse}`}
                    </td>
                    <td className="px-5 py-4">
                      <span
                        className={`rounded-full px-2.5 py-1 text-xs font-semibold ${movement.movement_type === "IN" ? "bg-emerald-50 text-emerald-700" : "bg-rose-50 text-rose-700"}`}
                      >
                        {movementLabel(movement.movement_type)}
                      </span>
                    </td>
                    <td className="px-5 py-4 font-semibold">{formatNumber(movement.quantity)}</td>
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
                  {movementType === "IN" ? t("inventory.dialogTitleIn") : t("inventory.dialogTitleOut")}
                </h2>
                <p className="mt-1 text-sm text-slate-500">{t("inventory.dialogSubtitle")}</p>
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
              <label className="block text-sm font-medium text-slate-700">
                {t("inventory.field.warehouse")}
                <select
                  required
                  value={form.warehouse_id}
                  onChange={(e) => setForm({ ...form, warehouse_id: e.target.value })}
                  className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5"
                >
                  <option value="">{t("inventory.selectWarehouse")}</option>
                  {warehouses.map((w) => (
                    <option key={w.id} value={w.id}>
                      {w.name}
                    </option>
                  ))}
                </select>
              </label>
              <label className="block text-sm font-medium text-slate-700">
                {t("inventory.field.product")}
                <select
                  required
                  value={form.product_id}
                  onChange={(e) => setForm({ ...form, product_id: e.target.value })}
                  className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5"
                >
                  <option value="">{t("inventory.selectProduct")}</option>
                  {products.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name} · {p.sku}
                    </option>
                  ))}
                </select>
              </label>
              <label className="block text-sm font-medium text-slate-700">
                {t("inventory.field.quantity")}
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
                {t("inventory.field.reference")}{" "}
                <span className="font-normal text-slate-400">{t("common.optional")}</span>
                <input
                  maxLength={100}
                  value={form.reference}
                  onChange={(e) => setForm({ ...form, reference: e.target.value })}
                  className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5"
                />
              </label>
              <label className="block text-sm font-medium text-slate-700">
                {t("inventory.field.notes")}{" "}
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
                  {t("common.cancel")}
                </button>
                <button type="submit" disabled={movementMutation.isPending} className="btn-primary disabled:opacity-60">
                  {movementMutation.isPending
                    ? t("common.saving")
                    : movementType === "IN"
                      ? t("inventory.confirmIn")
                      : t("inventory.confirmOut")}
                </button>
              </div>
            </form>
          </section>
        </div>
      )}
    </div>
  );
}
