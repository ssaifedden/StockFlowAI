import { BellRing, CheckCircle2 } from "lucide-react";
import { useLanguage } from "../../lib/i18n";
import AlertRow, { severityDotClass } from "./AlertRow";
import { useAlertNames, useAlerts } from "./useAlerts";
import type { AlertSeverity } from "./types";

const TOP = 5;
const SEVERITIES: AlertSeverity[] = ["HIGH", "MEDIUM", "LOW"];

/** Dashboard card: count per severity and the five most urgent open alerts. Shares the bell's cache. */
export default function AlertsCard() {
  const { t } = useLanguage();
  const { services, alerts, counts, errors, isLoading } = useAlerts();
  const names = useAlertNames(alerts);
  if (services.length === 0) return null;

  const failed = services.some((service) => errors[service]);
  const top = alerts.slice(0, TOP);

  return (
    <section className="card p-5 sm:p-6" aria-labelledby="dashboard-alerts-title">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-center gap-3">
          <span
            className={`rounded-xl p-2.5 ${counts.HIGH > 0 ? "bg-rose-50 text-rose-600" : "bg-brand-50 text-brand-600"}`}
          >
            <BellRing size={18} />
          </span>
          <div>
            <h2 id="dashboard-alerts-title" className="font-semibold text-slate-900">
              {t("alerts.title")}
            </h2>
            <p className="mt-1 text-sm text-slate-500">{t("alerts.dashboard.subtitle")}</p>
          </div>
        </div>
        <ul className="flex flex-wrap gap-2" aria-label={t("alerts.title")}>
          {SEVERITIES.map((severity) => (
            <li
              key={severity}
              className="inline-flex items-center gap-2 rounded-xl border border-slate-200 px-3 py-1.5 text-sm text-slate-600"
            >
              <span aria-hidden="true" className={`h-2.5 w-2.5 rounded-full ${severityDotClass[severity]}`} />
              <span>{t(`alerts.severity.${severity}` as const)}</span>
              <strong className={severity === "HIGH" && counts.HIGH > 0 ? "text-rose-600" : "text-slate-900"}>
                {isLoading ? "…" : counts[severity]}
              </strong>
            </li>
          ))}
        </ul>
      </div>

      {failed && (
        <p
          role="status"
          className="mt-4 rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800"
        >
          {t("alerts.dashboard.partial")}
        </p>
      )}

      {isLoading && top.length === 0 ? (
        <p className="mt-4 text-sm text-slate-500">{t("alerts.loading")}</p>
      ) : top.length === 0 ? (
        !failed && (
          <p className="mt-4 flex items-center gap-2 text-sm text-slate-600">
            <CheckCircle2 size={17} className="text-emerald-500" />
            <span>
              <strong className="text-slate-900">{t("alerts.emptyTitle")}</strong> · {t("alerts.emptyHint")}
            </span>
          </p>
        )
      ) : (
        <>
          <ul className="mt-3 divide-y divide-slate-100">
            {top.map((alert) => (
              <AlertRow key={alert.key} alert={alert} names={names} />
            ))}
          </ul>
          {alerts.length > TOP && (
            <p className="mt-1 text-xs text-slate-400">{t("alerts.dashboard.more", { count: alerts.length - TOP })}</p>
          )}
        </>
      )}
    </section>
  );
}
