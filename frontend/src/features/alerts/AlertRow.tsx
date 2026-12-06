import { X } from "lucide-react";
import { Link } from "react-router-dom";
import { currentIntlLocale, useLanguage } from "../../lib/i18n";
import { alertDetail, alertMessage, relativeAge, safeAlertLink } from "./alerts";
import type { Alert, AlertNames, AlertSeverity } from "./types";

export const severityDotClass: Record<AlertSeverity, string> = {
  HIGH: "bg-rose-500",
  MEDIUM: "bg-amber-500",
  LOW: "bg-sky-500",
};

export function SeverityDot({ severity }: { severity: AlertSeverity }) {
  const { t } = useLanguage();
  return (
    <span className="mt-1.5 flex shrink-0 items-center">
      <span aria-hidden="true" className={`h-2.5 w-2.5 rounded-full ${severityDotClass[severity] ?? "bg-slate-400"}`} />
      <span className="sr-only">{t(`alerts.severity.${severity}` as const)}</span>
    </span>
  );
}

interface AlertRowProps {
  alert: Alert;
  names: AlertNames;
  onOpen?: () => void;
  onDismiss?: (alert: Alert) => void;
}

/** One alert: severity dot, message (a link to the page that fixes it), age and an optional dismiss button. */
export default function AlertRow({ alert, names, onOpen, onDismiss }: AlertRowProps) {
  const { t } = useLanguage();
  const message = alertMessage(alert, t, names);
  const detail = alertDetail(alert);
  const age = relativeAge(alert.since, currentIntlLocale());

  return (
    <li className="flex items-start gap-3 py-3">
      <SeverityDot severity={alert.severity} />
      <div className="min-w-0 flex-1">
        <Link
          to={safeAlertLink(alert.link)}
          onClick={onOpen}
          className="text-sm text-slate-800 hover:text-brand-700 hover:underline focus-visible:underline"
        >
          {message}
        </Link>
        {detail && (
          <p className="mt-0.5 line-clamp-2 break-words text-xs text-slate-500" title={detail}>
            {detail}
          </p>
        )}
        {age && (
          <p className="mt-0.5 text-xs text-slate-400">
            <time dateTime={alert.since ?? undefined}>{age}</time>
          </p>
        )}
      </div>
      {onDismiss && (
        <button
          type="button"
          onClick={() => onDismiss(alert)}
          aria-label={t("alerts.dismissLabel", { message })}
          title={t("alerts.dismiss")}
          className="shrink-0 rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-100 hover:text-slate-700"
        >
          <X size={15} />
        </button>
      )}
    </li>
  );
}
