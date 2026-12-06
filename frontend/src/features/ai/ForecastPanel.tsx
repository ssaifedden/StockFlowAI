import { useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { Check, X } from "lucide-react";
import {
  Area,
  Bar,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import StatusBadge from "../../components/StatusBadge";
import { erpApi } from "../../lib/erpApi";
import { apiErrorMessage } from "../../lib/errors";
import { formatDate } from "../../lib/format";
import { useLanguage } from "../../lib/i18n";
import { queryKeys } from "../../lib/queryKeys";
import {
  buildExplanation,
  buildForecastSeries,
  formatPercent,
  formatQty,
  labelFor,
  riskTones,
  topFeatures,
} from "./replenishment";
import type { ForecastReport, ReplenishmentItem } from "./replenishment";

const HORIZON_DAYS = 28;

function shortDay(day: string) {
  const [year, month, date] = day.split("-").map(Number);
  return formatDate(new Date(year, month - 1, date), { day: "numeric", month: "short" });
}

interface ForecastPanelProps {
  item: ReplenishmentItem;
  historyDays: number;
  reviewDays: number;
  quantity: number;
  onClose: () => void;
}

/** Detail dialog: forecast chart, model accuracy and a plain-language explanation of the suggestion. */
export default function ForecastPanel({ item, historyDays, reviewDays, quantity, onClose }: ForecastPanelProps) {
  const { t, isRtl } = useLanguage();
  const forecastQuery = useQuery({
    queryKey: queryKeys.ai.forecast(item.product_id, HORIZON_DAYS),
    queryFn: () => erpApi.ai.forecast<ForecastReport>(item.product_id, { horizon_days: HORIZON_DAYS }),
    retry: false,
  });

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const data = forecastQuery.data;
  const series = data ? buildForecastSeries(data.history, data.forecast) : [];
  const explanation = buildExplanation(item, t, { historyDays, reviewDays, quantity });

  return (
    <div
      className="fixed inset-0 z-40 flex items-start justify-center overflow-y-auto bg-slate-950/40 p-4 sm:items-center"
      onClick={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <section
        role="dialog"
        aria-modal="true"
        aria-labelledby="forecast-title"
        className="w-full max-w-4xl rounded-2xl bg-white p-6 shadow-2xl"
      >
        <div className="flex items-start justify-between gap-4">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h2 id="forecast-title" className="text-lg font-semibold text-slate-950">
                {t("ai.detail.title", { name: item.product_name })}
              </h2>
              <StatusBadge tone={riskTones[item.risk]}>{labelFor(t, "ai.risk", item.risk)}</StatusBadge>
            </div>
            <p className="mt-1 text-sm text-slate-500">
              {t("ai.detail.subtitle", { sku: item.sku, days: HORIZON_DAYS })}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label={t("common.close")}
            className="rounded-lg p-2 text-slate-400 hover:bg-slate-100"
          >
            <X size={18} />
          </button>
        </div>

        <div className="mt-5 grid gap-6 lg:grid-cols-[1.5fr_1fr]">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">{t("ai.detail.chartTitle")}</h3>
            {data && (
              <p className="mt-1 text-xs text-slate-500">
                {t("ai.detail.evidence", {
                  total: formatQty(data.evidence.total_demand),
                  active: data.evidence.active_days,
                  days: data.evidence.history_days,
                })}
              </p>
            )}
            {forecastQuery.isLoading ? (
              <div className="flex h-64 items-center justify-center text-sm text-slate-500">
                {t("ai.detail.loading")}
              </div>
            ) : forecastQuery.isError ? (
              <div role="alert" className="flex h-64 flex-col items-center justify-center gap-2 text-sm text-rose-600">
                <span>{apiErrorMessage(forecastQuery.error)}</span>
                <button
                  type="button"
                  onClick={() => void forecastQuery.refetch()}
                  className="font-semibold underline underline-offset-2"
                >
                  {t("common.retry")}
                </button>
              </div>
            ) : (
              <div className="mt-4 h-64" dir="ltr">
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart data={series} margin={{ top: 8, right: 8, bottom: 0, left: 8 }}>
                    <CartesianGrid vertical={false} stroke="#f1f5f9" />
                    <XAxis
                      dataKey="date"
                      reversed={isRtl}
                      tickFormatter={shortDay}
                      tick={{ fontSize: 11, fill: "#94a3b8" }}
                      tickLine={false}
                      axisLine={{ stroke: "#e2e8f0" }}
                      interval="preserveStartEnd"
                      minTickGap={24}
                    />
                    <YAxis
                      orientation={isRtl ? "right" : "left"}
                      tickFormatter={(value: number) => formatQty(value)}
                      tick={{ fontSize: 11, fill: "#94a3b8" }}
                      tickLine={false}
                      axisLine={false}
                      width={36}
                    />
                    <Tooltip
                      cursor={{ fill: "#eff6ff" }}
                      labelFormatter={(label) => shortDay(String(label))}
                      formatter={(value, name) => [
                        Array.isArray(value)
                          ? `${formatQty(Number(value[0]))} – ${formatQty(Number(value[1]))}`
                          : formatQty(Number(value)),
                        String(name),
                      ]}
                      contentStyle={{ borderRadius: 12, borderColor: "#e2e8f0", fontSize: 12 }}
                    />
                    <Legend iconType="circle" iconSize={8} wrapperStyle={{ fontSize: 12 }} />
                    <Area
                      dataKey="band"
                      name={t("ai.series.band")}
                      type="monotone"
                      stroke="none"
                      fill="#10b981"
                      fillOpacity={0.15}
                      isAnimationActive={false}
                    />
                    <Bar
                      dataKey="history"
                      name={t("ai.series.history")}
                      fill="#2563eb"
                      radius={[3, 3, 0, 0]}
                      maxBarSize={8}
                    />
                    <Line
                      dataKey="forecast"
                      name={t("ai.series.forecast")}
                      type="monotone"
                      stroke="#10b981"
                      strokeWidth={2}
                      dot={false}
                    />
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
            )}

            {data && (
              <div className="mt-6">
                <h3 className="text-sm font-semibold text-slate-900">{t("ai.detail.models")}</h3>
                <p className="mt-1 text-xs text-slate-500">
                  {t("ai.detail.modelsHint", { days: data.evidence.holdout_days })}
                </p>
                <table className="mt-3 w-full text-sm">
                  <thead>
                    <tr className="border-b border-slate-100 text-xs text-slate-500">
                      <th className="py-2 text-start font-medium">{t("ai.detail.modelCol")}</th>
                      <th className="py-2 text-end font-medium">{t("ai.detail.wapeCol")}</th>
                      <th className="py-2 text-end font-medium">
                        <span className="sr-only">{t("ai.detail.selected")}</span>
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.models.map((model) => (
                      <tr
                        key={model.name}
                        className={`border-b border-slate-50 last:border-0 ${model.selected ? "font-semibold text-slate-900" : "text-slate-600"}`}
                      >
                        <td className="py-2">{labelFor(t, "ai.model", model.name)}</td>
                        <td className="py-2 text-end tabular-nums">
                          {model.wape === null ? t("ai.detail.notMeasured") : formatPercent(model.wape)}
                        </td>
                        <td className="py-2 text-end">
                          {model.selected && (
                            <span className="inline-flex items-center gap-1 text-xs text-emerald-700">
                              <Check size={14} />
                              {t("ai.detail.selected")}
                            </span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                {data.ml_model && (
                  <p className="mt-3 rounded-lg bg-slate-50 p-3 text-xs text-slate-600">
                    {data.ml_model.available
                      ? t("ai.detail.mlTrained", {
                          products: data.ml_model.trained_products,
                          samples: data.ml_model.training_samples,
                          features: topFeatures(data.ml_model)
                            .map((name) => labelFor(t, "ai.feature", name))
                            .join(", "),
                        })
                      : t("ai.detail.mlUnavailable")}
                  </p>
                )}
              </div>
            )}
          </div>

          <div className="space-y-5">
            <div className="rounded-xl bg-slate-50 p-4">
              <h3 className="text-sm font-semibold text-slate-900">{t("ai.detail.explanation")}</h3>
              <ul className="mt-2 space-y-1.5 text-sm text-slate-700">
                {explanation.map((line) => (
                  <li key={line}>{line}</li>
                ))}
              </ul>
            </div>
            {item.reasons.length > 0 && (
              <div>
                <h3 className="text-sm font-semibold text-slate-900">{t("ai.detail.reasons")}</h3>
                <ul className="mt-2 list-disc space-y-1 ps-5 text-sm text-slate-600">
                  {item.reasons.map((reason) => (
                    <li key={reason}>{labelFor(t, "ai.reason", reason)}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        </div>
      </section>
    </div>
  );
}
