import { useState } from "react";
import type { FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeftRight, ClipboardCheck, Plus, RefreshCw, X } from "lucide-react";
import { erpApi } from "../../lib/erpApi";
import { queryKeys } from "../../lib/queryKeys";
import { apiErrorMessage as errorMessage } from "../../lib/errors";
import { formatDateTime, formatNumber } from "../../lib/format";
import { useLanguage } from "../../lib/i18n";
import type { MessageKey } from "../../lib/i18n";

interface Warehouse {
  id: number;
  name: string;
  is_active: boolean;
}
interface Product {
  id: number;
  name: string;
  sku: string;
  unit?: string;
  is_active: boolean;
}
interface Balance {
  warehouse: number;
  product_id: number;
  quantity: string;
}
interface TransferItem {
  id: number;
  product_id: number;
  quantity: string;
}
interface Transfer {
  id: number;
  source_warehouse_name: string;
  destination_warehouse_name: string;
  status: string;
  reference: string;
  created_at: string;
  items: TransferItem[];
}
interface CountItem {
  id: number;
  product_id: number;
  system_quantity: string;
  counted_quantity: string;
  variance: string;
}
interface StockCount {
  id: number;
  warehouse_name: string;
  status: string;
  reference: string;
  completed_at: string;
  items: CountItem[];
}
interface Line {
  product_id: string;
  quantity: string;
}
const emptyLine: Line = { product_id: "", quantity: "1" };

const knownStatuses = new Set(["COMPLETED"]);

export default function StockOperationsPage() {
  const client = useQueryClient();
  const { t } = useLanguage();
  const statusLabel = (status: string) =>
    knownStatuses.has(status) ? t(`stockOperations.status.${status}` as MessageKey) : status;
  const [tab, setTab] = useState<"transfers" | "counts">("transfers");
  const [transferOpen, setTransferOpen] = useState(false);
  const [countOpen, setCountOpen] = useState(false);
  const [source, setSource] = useState("");
  const [destination, setDestination] = useState("");
  const [transferLines, setTransferLines] = useState<Line[]>([{ ...emptyLine }]);
  const [transferReference, setTransferReference] = useState("");
  const [transferNotes, setTransferNotes] = useState("");
  const [transferError, setTransferError] = useState("");
  const [countWarehouse, setCountWarehouse] = useState("");
  const [counted, setCounted] = useState<Record<number, string>>({});
  const [countReference, setCountReference] = useState("");
  const [countNotes, setCountNotes] = useState("");
  const [countError, setCountError] = useState("");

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
  const transfersQuery = useQuery({
    queryKey: queryKeys.inventory.transfers(),
    queryFn: () => erpApi.inventory.transfers.list<Transfer[]>(),
  });
  const countsQuery = useQuery({
    queryKey: queryKeys.inventory.counts(),
    queryFn: () => erpApi.inventory.counts.list<StockCount[]>(),
  });
  const warehouses = (warehousesQuery.data ?? []).filter((w) => w.is_active);
  const products = (productsQuery.data ?? []).filter((p) => p.is_active);
  const balances = balancesQuery.data ?? [];
  const selectedBalances = balances.filter((b) => String(b.warehouse) === countWarehouse);
  const systemQty = new Map(selectedBalances.map((b) => [b.product_id, b.quantity]));

  const transferMutation = useMutation({
    mutationFn: () =>
      erpApi.inventory.transfers.create<{ created: boolean; transfer: Transfer }, Record<string, unknown>>({
        source_warehouse_id: Number(source),
        destination_warehouse_id: Number(destination),
        idempotency_key: crypto.randomUUID(),
        reference: transferReference.trim(),
        notes: transferNotes.trim(),
        items: transferLines.map((line) => ({ product_id: Number(line.product_id), quantity: line.quantity })),
      }),
    onSuccess: async () => {
      await Promise.all([
        client.invalidateQueries({ queryKey: queryKeys.inventory.all }),
        client.invalidateQueries({ queryKey: queryKeys.reports.all }),
      ]);
      setTransferOpen(false);
      setTransferError("");
      setTransferLines([{ ...emptyLine }]);
      setTransferReference("");
      setTransferNotes("");
    },
    onError: (error) => setTransferError(errorMessage(error)),
  });
  const countMutation = useMutation({
    mutationFn: () =>
      erpApi.inventory.counts.create<{ created: boolean; stock_count: StockCount }, Record<string, unknown>>({
        warehouse_id: Number(countWarehouse),
        idempotency_key: crypto.randomUUID(),
        reference: countReference.trim(),
        notes: countNotes.trim(),
        items: products.map((product) => ({
          product_id: product.id,
          counted_quantity: counted[product.id] ?? systemQty.get(product.id) ?? "0",
        })),
      }),
    onSuccess: async () => {
      await Promise.all([
        client.invalidateQueries({ queryKey: queryKeys.inventory.all }),
        client.invalidateQueries({ queryKey: queryKeys.reports.all }),
      ]);
      setCountOpen(false);
      setCountError("");
      setCounted({});
      setCountReference("");
      setCountNotes("");
    },
    onError: (error) => setCountError(errorMessage(error)),
  });

  function openTransfer() {
    setSource(String(warehouses[0]?.id ?? ""));
    setDestination(String(warehouses[1]?.id ?? ""));
    setTransferLines([{ ...emptyLine, product_id: String(products[0]?.id ?? "") }]);
    setTransferError("");
    setTransferOpen(true);
  }
  function openCount() {
    const id = String(warehouses[0]?.id ?? "");
    setCountWarehouse(id);
    setCounted(
      Object.fromEntries(
        products.map((p) => [
          p.id,
          balances.find((b) => b.warehouse === Number(id) && b.product_id === p.id)?.quantity ?? "0",
        ]),
      ),
    );
    setCountError("");
    setCountOpen(true);
  }
  function submitTransfer(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setTransferError("");
    if (!source || !destination || source === destination) {
      setTransferError(t("stockOperations.error.twoWarehouses"));
      return;
    }
    if (
      !transferLines.length ||
      transferLines.some((l) => !l.product_id || !Number.isFinite(Number(l.quantity)) || Number(l.quantity) <= 0)
    ) {
      setTransferError(t("stockOperations.error.lines"));
      return;
    }
    if (new Set(transferLines.map((l) => l.product_id)).size !== transferLines.length) {
      setTransferError(t("stockOperations.error.duplicateProduct"));
      return;
    }
    transferMutation.mutate();
  }
  function submitCount(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setCountError("");
    if (!countWarehouse) {
      setCountError(t("stockOperations.error.chooseWarehouse"));
      return;
    }
    const invalid = products.some(
      (p) =>
        !Number.isFinite(Number(counted[p.id] ?? systemQty.get(p.id) ?? "0")) ||
        Number(counted[p.id] ?? systemQty.get(p.id) ?? "0") < 0,
    );
    if (invalid) {
      setCountError(t("stockOperations.error.countedNegative"));
      return;
    }
    if (!products.length) {
      setCountError(t("stockOperations.error.noProducts"));
      return;
    }
    countMutation.mutate();
  }

  const isLoading =
    warehousesQuery.isLoading ||
    productsQuery.isLoading ||
    balancesQuery.isLoading ||
    transfersQuery.isLoading ||
    countsQuery.isLoading;
  const queryError =
    warehousesQuery.error || productsQuery.error || balancesQuery.error || transfersQuery.error || countsQuery.error;
  return (
    <div className="space-y-6">
      <header className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <p className="text-sm font-medium text-slate-500">{t("stockOperations.kicker")}</p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-slate-950">{t("stockOperations.title")}</h1>
          <p className="mt-1 text-sm text-slate-500">{t("stockOperations.subtitle")}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            className="btn-secondary"
            onClick={() => void Promise.all([transfersQuery.refetch(), countsQuery.refetch(), balancesQuery.refetch()])}
          >
            <RefreshCw size={15} /> {t("common.refresh")}
          </button>
          <button
            className="btn-primary"
            onClick={() => (tab === "transfers" ? openTransfer() : openCount())}
            disabled={isLoading || !warehouses.length || !products.length}
          >
            {tab === "transfers" ? (
              <>
                <ArrowLeftRight size={16} /> {t("stockOperations.newTransfer")}
              </>
            ) : (
              <>
                <ClipboardCheck size={16} /> {t("stockOperations.startCount")}
              </>
            )}
          </button>
        </div>
      </header>
      <div className="flex gap-2 border-b border-slate-200">
        <button
          onClick={() => setTab("transfers")}
          className={`border-b-2 px-4 py-3 text-sm font-semibold ${tab === "transfers" ? "border-brand-600 text-brand-700" : "border-transparent text-slate-500"}`}
        >
          {t("stockOperations.tab.transfers", { count: transfersQuery.data?.length ?? 0 })}
        </button>
        <button
          onClick={() => setTab("counts")}
          className={`border-b-2 px-4 py-3 text-sm font-semibold ${tab === "counts" ? "border-brand-600 text-brand-700" : "border-transparent text-slate-500"}`}
        >
          {t("stockOperations.tab.counts", { count: countsQuery.data?.length ?? 0 })}
        </button>
      </div>
      {queryError && (
        <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
          {errorMessage(queryError)}{" "}
          <button
            className="ms-2 font-semibold underline"
            onClick={() =>
              void Promise.all([
                warehousesQuery.refetch(),
                productsQuery.refetch(),
                balancesQuery.refetch(),
                transfersQuery.refetch(),
                countsQuery.refetch(),
              ])
            }
          >
            {t("common.retry")}
          </button>
        </div>
      )}
      {isLoading ? (
        <div className="card p-8 text-center text-sm text-slate-500">{t("stockOperations.loading")}</div>
      ) : tab === "transfers" ? (
        <section className="card overflow-hidden">
          <div className="border-b border-slate-100 p-5">
            <h2 className="font-semibold text-slate-900">{t("stockOperations.transfersTitle")}</h2>
            <p className="mt-1 text-sm text-slate-500">{t("stockOperations.transfersSubtitle")}</p>
          </div>
          {(transfersQuery.data ?? []).length === 0 ? (
            <p className="p-8 text-center text-sm text-slate-500">{t("stockOperations.noTransfers")}</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-start text-sm">
                <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                  <tr>
                    <th className="p-4">{t("stockOperations.col.date")}</th>
                    <th className="p-4">{t("stockOperations.col.from")}</th>
                    <th className="p-4">{t("stockOperations.col.to")}</th>
                    <th className="p-4">{t("stockOperations.col.items")}</th>
                    <th className="p-4">{t("stockOperations.col.reference")}</th>
                    <th className="p-4">{t("stockOperations.col.status")}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {transfersQuery.data!.map((transfer) => (
                    <tr key={transfer.id}>
                      <td className="p-4 whitespace-nowrap">{formatDateTime(transfer.created_at)}</td>
                      <td className="p-4">{transfer.source_warehouse_name}</td>
                      <td className="p-4">{transfer.destination_warehouse_name}</td>
                      <td className="p-4">
                        {t("stockOperations.itemsSummary", {
                          lines: formatNumber(transfer.items.length),
                          units: formatNumber(transfer.items.reduce((s, i) => s + Number(i.quantity), 0)),
                        })}
                      </td>
                      <td className="p-4">{transfer.reference || "—"}</td>
                      <td className="p-4">
                        <span className="rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-emerald-700">
                          {statusLabel(transfer.status)}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      ) : (
        <section className="card overflow-hidden">
          <div className="border-b border-slate-100 p-5">
            <h2 className="font-semibold text-slate-900">{t("stockOperations.countsTitle")}</h2>
            <p className="mt-1 text-sm text-slate-500">{t("stockOperations.countsSubtitle")}</p>
          </div>
          {(countsQuery.data ?? []).length === 0 ? (
            <p className="p-8 text-center text-sm text-slate-500">{t("stockOperations.noCounts")}</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-start text-sm">
                <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                  <tr>
                    <th className="p-4">{t("stockOperations.col.completed")}</th>
                    <th className="p-4">{t("stockOperations.col.warehouse")}</th>
                    <th className="p-4">{t("stockOperations.col.products")}</th>
                    <th className="p-4">{t("stockOperations.col.netVariance")}</th>
                    <th className="p-4">{t("stockOperations.col.reference")}</th>
                    <th className="p-4">{t("stockOperations.col.status")}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {countsQuery.data!.map((c) => (
                    <tr key={c.id}>
                      <td className="p-4 whitespace-nowrap">{formatDateTime(c.completed_at)}</td>
                      <td className="p-4">{c.warehouse_name}</td>
                      <td className="p-4">{formatNumber(c.items.length)}</td>
                      <td
                        className={`p-4 font-semibold ${c.items.reduce((s, i) => s + Number(i.variance), 0) < 0 ? "text-rose-600" : "text-emerald-700"}`}
                      >
                        {formatNumber(c.items.reduce((s, i) => s + Number(i.variance), 0))}
                      </td>
                      <td className="p-4">{c.reference || "—"}</td>
                      <td className="p-4">
                        <span className="rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-emerald-700">
                          {statusLabel(c.status)}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {transferOpen && (
        <div className="fixed inset-0 z-30 flex items-center justify-center bg-slate-950/40 p-4">
          <form
            onSubmit={submitTransfer}
            className="max-h-[90vh] w-full max-w-2xl space-y-5 overflow-y-auto rounded-2xl bg-white p-6 shadow-2xl"
          >
            <div className="flex items-start justify-between">
              <div>
                <h2 className="text-lg font-semibold">{t("stockOperations.transferDialogTitle")}</h2>
                <p className="mt-1 text-sm text-slate-500">{t("stockOperations.transferDialogSubtitle")}</p>
              </div>
              <button type="button" onClick={() => setTransferOpen(false)} aria-label={t("common.close")}>
                <X size={20} />
              </button>
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <label className="text-sm font-medium">
                {t("stockOperations.sourceWarehouse")}
                <select
                  required
                  value={source}
                  onChange={(e) => setSource(e.target.value)}
                  className="input mt-1 w-full"
                >
                  {warehouses.map((w) => (
                    <option key={w.id} value={w.id}>
                      {w.name}
                    </option>
                  ))}
                </select>
              </label>
              <label className="text-sm font-medium">
                {t("stockOperations.destinationWarehouse")}
                <select
                  required
                  value={destination}
                  onChange={(e) => setDestination(e.target.value)}
                  className="input mt-1 w-full"
                >
                  {warehouses.map((w) => (
                    <option key={w.id} value={w.id}>
                      {w.name}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-semibold">{t("stockOperations.productsHeading")}</h3>
                <button
                  type="button"
                  className="btn-secondary"
                  onClick={() =>
                    setTransferLines((lines) => [
                      ...lines,
                      {
                        ...emptyLine,
                        product_id: String(
                          products.find((p) => !lines.some((l) => l.product_id === String(p.id)))?.id ?? "",
                        ),
                      },
                    ])
                  }
                >
                  <Plus size={14} /> {t("stockOperations.addLine")}
                </button>
              </div>
              {transferLines.map((line, index) => (
                <div key={index} className="grid grid-cols-[1fr_120px_36px] gap-2">
                  <select
                    required
                    value={line.product_id}
                    onChange={(e) =>
                      setTransferLines((rows) =>
                        rows.map((r, i) => (i === index ? { ...r, product_id: e.target.value } : r)),
                      )
                    }
                    className="input min-w-0"
                  >
                    <option value="">{t("stockOperations.selectProduct")}</option>
                    {products.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.name} · {p.sku}
                      </option>
                    ))}
                  </select>
                  <input
                    required
                    type="number"
                    min="0.001"
                    step="0.001"
                    value={line.quantity}
                    onChange={(e) =>
                      setTransferLines((rows) =>
                        rows.map((r, i) => (i === index ? { ...r, quantity: e.target.value } : r)),
                      )
                    }
                    className="input"
                    aria-label={t("stockOperations.transferQuantity")}
                  />
                  <button
                    type="button"
                    disabled={transferLines.length === 1}
                    onClick={() => setTransferLines((rows) => rows.filter((_, i) => i !== index))}
                    className="rounded-lg border border-slate-200 text-slate-500 disabled:opacity-30"
                    aria-label={t("stockOperations.removeLine")}
                  >
                    <X size={16} />
                  </button>
                </div>
              ))}
            </div>
            <label className="block text-sm font-medium">
              {t("stockOperations.field.reference")}
              <input
                value={transferReference}
                onChange={(e) => setTransferReference(e.target.value)}
                maxLength={100}
                className="input mt-1 w-full"
              />
            </label>
            <label className="block text-sm font-medium">
              {t("stockOperations.field.notes")}
              <textarea
                value={transferNotes}
                onChange={(e) => setTransferNotes(e.target.value)}
                className="input mt-1 w-full"
                rows={2}
              />
            </label>
            {transferError && (
              <p role="alert" className="text-sm text-rose-600">
                {transferError}
              </p>
            )}
            <div className="flex justify-end gap-2">
              <button type="button" className="btn-secondary" onClick={() => setTransferOpen(false)}>
                {t("common.cancel")}
              </button>
              <button disabled={transferMutation.isPending} className="btn-primary">
                {transferMutation.isPending ? t("stockOperations.processing") : t("stockOperations.completeTransfer")}
              </button>
            </div>
          </form>
        </div>
      )}

      {countOpen && (
        <div className="fixed inset-0 z-30 flex items-center justify-center bg-slate-950/40 p-4">
          <form
            onSubmit={submitCount}
            className="max-h-[90vh] w-full max-w-3xl space-y-5 overflow-y-auto rounded-2xl bg-white p-6 shadow-2xl"
          >
            <div className="flex items-start justify-between">
              <div>
                <h2 className="text-lg font-semibold">{t("stockOperations.countDialogTitle")}</h2>
                <p className="mt-1 text-sm text-slate-500">{t("stockOperations.countDialogSubtitle")}</p>
              </div>
              <button type="button" onClick={() => setCountOpen(false)} aria-label={t("common.close")}>
                <X size={20} />
              </button>
            </div>
            <label className="block text-sm font-medium">
              {t("stockOperations.field.warehouse")}
              <select
                required
                value={countWarehouse}
                onChange={(e) => {
                  setCountWarehouse(e.target.value);
                  setCounted(
                    Object.fromEntries(
                      products.map((p) => [
                        p.id,
                        balances.find((b) => b.warehouse === Number(e.target.value) && b.product_id === p.id)
                          ?.quantity ?? "0",
                      ]),
                    ),
                  );
                }}
                className="input mt-1 w-full"
              >
                {warehouses.map((w) => (
                  <option key={w.id} value={w.id}>
                    {w.name}
                  </option>
                ))}
              </select>
            </label>
            <div className="overflow-x-auto rounded-xl border border-slate-200">
              <table className="w-full text-sm">
                <thead className="bg-slate-50 text-start text-xs uppercase text-slate-500">
                  <tr>
                    <th className="p-3">{t("stockOperations.col.product")}</th>
                    <th className="p-3">{t("stockOperations.col.systemQty")}</th>
                    <th className="p-3">{t("stockOperations.col.countedQty")}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {products.map((p) => (
                    <tr key={p.id}>
                      <td className="p-3">
                        <p className="font-medium">{p.name}</p>
                        <p className="text-xs text-slate-500">{p.sku}</p>
                      </td>
                      <td className="p-3">{formatNumber(systemQty.get(p.id) ?? "0")}</td>
                      <td className="p-3">
                        <input
                          type="number"
                          min="0"
                          step="0.001"
                          required
                          value={counted[p.id] ?? systemQty.get(p.id) ?? "0"}
                          onChange={(e) => setCounted((old) => ({ ...old, [p.id]: e.target.value }))}
                          className="input w-36"
                          aria-label={t("stockOperations.countedQtyFor", { name: p.name })}
                        />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <label className="block text-sm font-medium">
              {t("stockOperations.field.reference")}
              <input
                value={countReference}
                onChange={(e) => setCountReference(e.target.value)}
                maxLength={100}
                className="input mt-1 w-full"
              />
            </label>
            <label className="block text-sm font-medium">
              {t("stockOperations.field.notes")}
              <textarea
                value={countNotes}
                onChange={(e) => setCountNotes(e.target.value)}
                className="input mt-1 w-full"
                rows={2}
              />
            </label>
            {countError && (
              <p role="alert" className="text-sm text-rose-600">
                {countError}
              </p>
            )}
            <div className="flex justify-end gap-2">
              <button type="button" className="btn-secondary" onClick={() => setCountOpen(false)}>
                {t("common.cancel")}
              </button>
              <button disabled={countMutation.isPending} className="btn-primary">
                {countMutation.isPending ? t("stockOperations.applying") : t("stockOperations.applyCount")}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
