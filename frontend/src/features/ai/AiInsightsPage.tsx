import { useCallback, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CloudOff, PackageCheck, ShoppingBag, Sparkles, TrendingDown } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { Link } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { useConfirm } from "../../components/ConfirmDialog";
import EmptyState from "../../components/EmptyState";
import StatusBadge from "../../components/StatusBadge";
import { erpApi } from "../../lib/erpApi";
import { apiErrorMessage } from "../../lib/errors";
import { formatDateTime, formatMoney, localDateValue } from "../../lib/format";
import { useLanguage } from "../../lib/i18n";
import { queryKeys } from "../../lib/queryKeys";
import ForecastPanel from "./ForecastPanel";
import {
  buildDraftOrders,
  canOrder,
  filterItems,
  formatPercent,
  formatQty,
  isServiceUnavailable,
  labelFor,
  leadTimeLabel,
  lineValue,
  parseQuantity,
  riskTones,
} from "./replenishment";
import type { DraftOrder, ReplenishmentItem, ReplenishmentReport, RiskFilter } from "./replenishment";

interface CreatedOrder {
  id: number;
  order_number: string;
}

interface CreationResult {
  created: string[];
  failed: { supplier: string; error: string }[];
}

export default function AiInsightsPage() {
  const { t } = useLanguage();
  const { can } = useAuth();
  const confirm = useConfirm();
  const client = useQueryClient();
  const canManage = can("MANAGE_PURCHASES");

  const [filter, setFilter] = useState<RiskFilter>("all");
  const [detailId, setDetailId] = useState<number | null>(null);
  // Selection and edited quantities belong to one calculation; a refresh with a new generated_at resets them.
  const [selection, setSelection] = useState<{ key: string; ids: Set<number> } | null>(null);
  const [edits, setEdits] = useState<{ key: string; values: Record<number, string> } | null>(null);
  const [result, setResult] = useState<CreationResult | null>(null);

  const query = useQuery({
    queryKey: queryKeys.ai.replenishment,
    queryFn: () => erpApi.ai.replenishment<ReplenishmentReport>(),
    retry: (count, error) => !isServiceUnavailable(error) && count < 2,
  });
  const report = query.data;
  const items = useMemo(() => report?.items ?? [], [report]);
  const reportKey = report?.generated_at ?? "";
  const currency = report?.currency || "MAD";

  const defaultSelected = useMemo(() => new Set(items.filter(canOrder).map((item) => item.product_id)), [items]);
  const selected = selection && selection.key === reportKey ? selection.ids : defaultSelected;
  const quantities = useMemo(() => (edits && edits.key === reportKey ? edits.values : {}), [edits, reportKey]);
  const quantityOf = useCallback(
    (item: ReplenishmentItem) => parseQuantity(quantities[item.product_id], item.suggested_quantity),
    [quantities],
  );

  const visible = filterItems(items, filter);
  const orderable = visible.filter(canOrder);
  const allVisibleSelected = orderable.length > 0 && orderable.every((item) => selected.has(item.product_id));

  function toggle(productId: number, checked: boolean) {
    const ids = new Set(selected);
    if (checked) ids.add(productId);
    else ids.delete(productId);
    setSelection({ key: reportKey, ids });
  }

  function toggleAll(checked: boolean) {
    const ids = new Set(selected);
    for (const item of orderable) {
      if (checked) ids.add(item.product_id);
      else ids.delete(item.product_id);
    }
    setSelection({ key: reportKey, ids });
  }

  function setQuantity(productId: number, value: string) {
    setEdits({ key: reportKey, values: { ...quantities, [productId]: value } });
  }

  const drafts = useMemo(() => {
    if (!report) return [];
    return buildDraftOrders(report.items, {
      selected,
      quantities,
      today: localDateValue(new Date()),
      currency,
      notes: t("ai.orderNotes", { model: report.model_version, date: report.generated_at.slice(0, 10) }),
      uniqueSuffix: String(Date.now()).slice(-5),
    });
  }, [report, selected, quantities, currency, t]);
  const draftLines = drafts.reduce((sum, draft) => sum + draft.body.items.length, 0);
  const draftValue = drafts.reduce((sum, draft) => sum + draft.value, 0);

  const createMutation = useMutation({
    mutationFn: async (orders: DraftOrder[]) => {
      const outcome: CreationResult & { createdProducts: number[] } = { created: [], failed: [], createdProducts: [] };
      // One request per supplier, sequentially, so a failure for one supplier does not hide the others.
      for (const draft of orders) {
        try {
          const order = await erpApi.purchases.orders.create<CreatedOrder, DraftOrder["body"]>(draft.body);
          outcome.created.push(order.order_number);
          outcome.createdProducts.push(...draft.productIds);
        } catch (error) {
          outcome.failed.push({ supplier: draft.supplierName, error: apiErrorMessage(error) });
        }
      }
      return outcome;
    },
    onSuccess: (outcome) => {
      setResult({ created: outcome.created, failed: outcome.failed });
      // Avoid creating the same orders twice: unselect what was created.
      const ids = new Set(selected);
      for (const id of outcome.createdProducts) ids.delete(id);
      setSelection({ key: reportKey, ids });
    },
    onSettled: async () => {
      await Promise.all([
        client.invalidateQueries({ queryKey: queryKeys.purchases.all }),
        client.invalidateQueries({ queryKey: queryKeys.ai.all }),
      ]);
    },
  });

  async function createDrafts() {
    if (drafts.length === 0) return;
    const ok = await confirm({
      message: t("ai.confirmCreate", {
        count: drafts.length,
        lines: draftLines,
        value: formatMoney(draftValue, currency),
      }),
      confirmLabel: t("ai.confirmLabel"),
    });
    if (!ok) return;
    setResult(null);
    createMutation.mutate(drafts);
  }

  const detailItem = detailId === null ? undefined : items.find((item) => item.product_id === detailId);

  const kpis: { label: string; value: string; hint: string; icon: LucideIcon; tone: string }[] = report
    ? [
        {
          label: t("ai.kpi.highRisk"),
          value: String(report.summary.high_risk),
          hint: t("ai.kpi.highRiskHint"),
          icon: AlertTriangle,
          tone: "bg-rose-50 text-rose-600",
        },
        {
          label: t("ai.kpi.mediumRisk"),
          value: String(report.summary.medium_risk),
          hint: t("ai.kpi.mediumRiskHint"),
          icon: TrendingDown,
          tone: "bg-amber-50 text-amber-600",
        },
        {
          label: t("ai.kpi.lines"),
          value: String(report.summary.suggested_lines),
          hint: t("ai.kpi.linesHint", { count: report.summary.products }),
          icon: PackageCheck,
          tone: "bg-brand-50 text-brand-600",
        },
        {
          label: t("ai.kpi.value"),
          value: formatMoney(report.summary.suggested_value, currency),
          hint: t("ai.kpi.valueHint"),
          icon: ShoppingBag,
          tone: "bg-emerald-50 text-emerald-600",
        },
      ]
    : [];

  const filters: { id: RiskFilter; label: string }[] = [
    { id: "all", label: t("ai.filter.all", { count: items.length }) },
    { id: "toOrder", label: t("ai.filter.toOrder", { count: filterItems(items, "toOrder").length }) },
    { id: "high", label: t("ai.filter.high", { count: filterItems(items, "high").length }) },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div className="min-w-0">
          <p className="flex items-center gap-2 text-sm font-medium text-slate-500">
            <Sparkles size={15} className="text-brand-600" />
            {t("ai.kicker")}
          </p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-slate-950">{t("ai.title")}</h1>
          <p className="mt-1 max-w-3xl text-sm text-slate-500">
            {t("ai.subtitle", {
              days: report?.history_days ?? 90,
              level: formatPercent(report?.service_level ?? 0.95),
            })}
          </p>
          {report && (
            <p className="mt-1 text-xs text-slate-400">
              {t("ai.generatedAt", { date: formatDateTime(report.generated_at), model: report.model_version })}
            </p>
          )}
        </div>
        <button
          type="button"
          onClick={() => void query.refetch()}
          disabled={query.isFetching}
          className="btn-secondary disabled:cursor-wait disabled:opacity-60"
        >
          {query.isFetching ? t("common.refreshing") : t("common.refresh")}
        </button>
      </div>

      {query.isLoading ? (
        <div role="status" className="card p-10 text-center text-sm text-slate-500">
          {t("ai.loading")}
        </div>
      ) : query.isError ? (
        <div className="card">
          <EmptyState
            icon={isServiceUnavailable(query.error) ? CloudOff : AlertTriangle}
            title={isServiceUnavailable(query.error) ? t("ai.unavailableTitle") : t("ai.errorTitle")}
            description={isServiceUnavailable(query.error) ? t("ai.unavailableHint") : apiErrorMessage(query.error)}
            action={
              <button type="button" onClick={() => void query.refetch()} className="btn-secondary">
                {t("common.retry")}
              </button>
            }
          />
        </div>
      ) : !report || items.length === 0 ? (
        <div className="card">
          <EmptyState icon={Sparkles} title={t("ai.emptyTitle")} description={t("ai.emptyHint")} />
        </div>
      ) : (
        <>
          <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {kpis.map(({ label, value, hint, icon: Icon, tone }) => (
              <article key={label} className="card p-5">
                <div className="flex items-center justify-between gap-3">
                  <span className="text-sm font-medium text-slate-500">{label}</span>
                  <span className={`rounded-xl p-2.5 ${tone}`}>
                    <Icon size={18} />
                  </span>
                </div>
                <strong className="mt-4 block text-2xl font-semibold tracking-tight text-slate-950">{value}</strong>
                <p className="mt-1 text-xs text-slate-400">{hint}</p>
              </article>
            ))}
          </section>

          {result && (
            <div className="space-y-2">
              {result.created.length > 0 && (
                <div
                  role="status"
                  className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800"
                >
                  <span>{t("ai.created", { numbers: result.created.join(", ") })}</span>
                  <Link to="/purchases" className="font-semibold underline underline-offset-2">
                    {t("ai.createdLink")}
                  </Link>
                </div>
              )}
              {result.failed.length > 0 && (
                <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
                  <p className="font-semibold">{t("ai.createFailedTitle")}</p>
                  <ul className="mt-1 list-disc ps-5">
                    {result.failed.map((failure) => (
                      <li key={failure.supplier}>
                        {t("ai.createFailed", { supplier: failure.supplier, error: failure.error })}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}

          <section className="card overflow-hidden">
            <div className="flex flex-col gap-3 border-b border-slate-100 p-4 lg:flex-row lg:items-center lg:justify-between">
              <div role="group" aria-label={t("ai.filter.label")} className="flex flex-wrap gap-2">
                {filters.map(({ id, label }) => (
                  <button
                    key={id}
                    type="button"
                    aria-pressed={filter === id}
                    onClick={() => setFilter(id)}
                    className={`rounded-full px-3 py-1.5 text-xs font-semibold transition ${
                      filter === id ? "bg-brand-600 text-white" : "bg-slate-100 text-slate-600 hover:bg-slate-200"
                    }`}
                  >
                    {label}
                  </button>
                ))}
              </div>
              {canManage ? (
                <div className="flex flex-wrap items-center gap-3">
                  <span className="text-xs text-slate-500">
                    {drafts.length > 0
                      ? t("ai.selectionSummary", {
                          lines: draftLines,
                          suppliers: drafts.length,
                          value: formatMoney(draftValue, currency),
                        })
                      : t("ai.selectionNone")}
                  </span>
                  <button
                    type="button"
                    onClick={() => void createDrafts()}
                    disabled={drafts.length === 0 || createMutation.isPending}
                    className="btn-primary disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    {createMutation.isPending ? t("ai.creating") : t("ai.create")}
                  </button>
                </div>
              ) : (
                <p className="text-xs text-slate-500">{t("ai.readOnlyHint", { permission: "MANAGE_PURCHASES" })}</p>
              )}
            </div>

            {visible.length === 0 ? (
              <EmptyState title={t("ai.filterEmpty")} />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[1100px] text-sm">
                  <thead className="bg-slate-50 text-xs text-slate-500">
                    <tr>
                      {canManage && (
                        <th className="w-10 px-4 py-3">
                          <input
                            type="checkbox"
                            aria-label={t("ai.selectAll")}
                            checked={allVisibleSelected}
                            disabled={orderable.length === 0}
                            onChange={(event) => toggleAll(event.target.checked)}
                          />
                        </th>
                      )}
                      <th className="px-4 py-3 text-start font-medium">{t("ai.col.risk")}</th>
                      <th className="px-4 py-3 text-start font-medium">{t("ai.col.product")}</th>
                      <th className="px-4 py-3 text-end font-medium">{t("ai.col.onHand")}</th>
                      <th className="px-4 py-3 text-end font-medium">{t("ai.col.daysOfStock")}</th>
                      <th className="px-4 py-3 text-end font-medium">{t("ai.col.weeklyDemand")}</th>
                      <th className="px-4 py-3 text-start font-medium">{t("ai.col.leadTime")}</th>
                      <th className="px-4 py-3 text-end font-medium">{t("ai.col.reorderPoint")}</th>
                      <th className="px-4 py-3 text-end font-medium">{t("ai.col.suggested")}</th>
                      <th className="px-4 py-3 text-start font-medium">{t("ai.col.supplier")}</th>
                      <th className="px-4 py-3 text-end font-medium">{t("ai.col.value")}</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {visible.map((item) => {
                      const orderableRow = canOrder(item);
                      const quantity = quantityOf(item);
                      const value = lineValue(item, quantity);
                      return (
                        <tr
                          key={item.product_id}
                          onClick={() => setDetailId(item.product_id)}
                          className="cursor-pointer transition hover:bg-slate-50"
                        >
                          {canManage && (
                            <td className="px-4 py-3" onClick={(event) => event.stopPropagation()}>
                              {orderableRow && (
                                <input
                                  type="checkbox"
                                  aria-label={t("ai.selectRow", { name: item.product_name })}
                                  checked={selected.has(item.product_id)}
                                  onChange={(event) => toggle(item.product_id, event.target.checked)}
                                />
                              )}
                            </td>
                          )}
                          <td className="px-4 py-3">
                            <StatusBadge tone={riskTones[item.risk]}>{labelFor(t, "ai.risk", item.risk)}</StatusBadge>
                          </td>
                          <td className="px-4 py-3">
                            <button
                              type="button"
                              className="text-start font-medium text-slate-900 hover:text-brand-700"
                              aria-label={t("ai.openDetail", { name: item.product_name })}
                            >
                              {item.product_name}
                            </button>
                            <p className="text-xs text-slate-400">{item.sku}</p>
                          </td>
                          <td className="px-4 py-3 text-end tabular-nums">
                            {formatQty(item.on_hand)}
                            {item.on_order > 0 && (
                              <span className="block text-xs text-slate-400">+{formatQty(item.on_order)}</span>
                            )}
                          </td>
                          <td className="px-4 py-3 text-end tabular-nums">
                            {item.days_of_stock === null
                              ? t("ai.noCover")
                              : t("ai.days", { days: formatQty(item.days_of_stock) })}
                          </td>
                          <td className="px-4 py-3 text-end tabular-nums">{formatQty(item.weekly_demand)}</td>
                          <td className="px-4 py-3 text-slate-600">{leadTimeLabel(item, t)}</td>
                          <td className="px-4 py-3 text-end tabular-nums">{formatQty(item.reorder_point)}</td>
                          <td
                            className="px-4 py-3 text-end"
                            onClick={(event) => orderableRow && canManage && event.stopPropagation()}
                          >
                            {canManage && orderableRow ? (
                              <input
                                type="number"
                                min={0}
                                step={1}
                                inputMode="numeric"
                                aria-label={t("ai.quantityLabel", { name: item.product_name })}
                                value={quantities[item.product_id] ?? String(item.suggested_quantity)}
                                onChange={(event) => setQuantity(item.product_id, event.target.value)}
                                className="w-20 rounded-lg border border-slate-200 px-2 py-1 text-end tabular-nums outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
                              />
                            ) : (
                              <span className="tabular-nums">{formatQty(item.suggested_quantity, 0)}</span>
                            )}
                          </td>
                          <td className="px-4 py-3 text-slate-600">
                            {item.supplier_name ?? <span className="text-slate-400">{t("ai.noSupplier")}</span>}
                          </td>
                          <td className="px-4 py-3 text-end tabular-nums">
                            {quantity <= 0 ? (
                              "—"
                            ) : value === null ? (
                              <span className="text-xs text-slate-400">{t("ai.costUnknown")}</span>
                            ) : (
                              formatMoney(value, currency)
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}

      {detailItem && report && (
        <ForecastPanel
          item={detailItem}
          historyDays={report.history_days}
          reviewDays={report.review_days}
          quantity={quantityOf(detailItem)}
          onClose={() => setDetailId(null)}
        />
      )}
    </div>
  );
}
