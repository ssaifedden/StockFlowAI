import { useEffect, useId, useRef, useState } from "react";
import { Bell, CheckCircle2, X } from "lucide-react";
import { useLanguage } from "../../lib/i18n";
import AlertRow from "./AlertRow";
import { useAlertNames, useAlerts } from "./useAlerts";
import type { Alert } from "./types";

/** Header bell: badge with the open alerts, and a popover that lists and dismisses them. */
export default function AlertsBell() {
  const { t } = useLanguage();
  const { services, alerts, counts, errors, isLoading, dismiss, dismissAll } = useAlerts();
  const names = useAlertNames(alerts);
  const [open, setOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);
  const buttonRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const panelId = useId();
  const titleId = useId();

  useEffect(() => {
    if (!open) return;
    panelRef.current?.focus();
    const onPointerDown = (event: MouseEvent | TouchEvent) => {
      if (!containerRef.current?.contains(event.target as Node)) setOpen(false);
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setOpen(false);
      buttonRef.current?.focus();
    };
    document.addEventListener("mousedown", onPointerDown);
    document.addEventListener("touchstart", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      document.removeEventListener("touchstart", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  if (services.length === 0) return null;

  const count = alerts.length;
  const failed = services.filter((service) => errors[service]);

  function handleDismiss(alert: Alert) {
    dismiss(alert.key);
    // The button that had focus is gone; keep focus inside the panel.
    panelRef.current?.focus();
  }

  return (
    <div ref={containerRef} className="relative">
      <button
        ref={buttonRef}
        type="button"
        onClick={() => setOpen((value) => !value)}
        aria-label={t("alerts.bellLabel", { count })}
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-controls={open ? panelId : undefined}
        title={t("alerts.title")}
        className="relative flex h-9 w-9 items-center justify-center rounded-full border border-slate-200 bg-white text-slate-600 transition hover:bg-slate-50 hover:text-slate-900"
      >
        <Bell size={17} />
        {count > 0 && (
          <span
            data-testid="alerts-badge"
            aria-hidden="true"
            className={`absolute -end-1 -top-1 flex h-[18px] min-w-[18px] items-center justify-center rounded-full px-1 text-[10px] font-bold leading-none text-white ring-2 ring-white ${
              counts.HIGH > 0 ? "bg-rose-600" : "bg-amber-500"
            }`}
          >
            {count > 99 ? "99+" : count}
          </span>
        )}
      </button>

      {open && (
        <div
          ref={panelRef}
          id={panelId}
          role="dialog"
          aria-labelledby={titleId}
          tabIndex={-1}
          className="absolute end-0 top-full z-30 mt-2 w-[min(24rem,calc(100vw-2rem))] rounded-2xl border border-slate-200 bg-white text-start shadow-lg outline-none"
        >
          <div className="flex items-start justify-between gap-3 border-b border-slate-100 px-4 py-3">
            <div>
              <h2 id={titleId} className="text-sm font-semibold text-slate-900">
                {t("alerts.title")}
              </h2>
              <p className="mt-0.5 text-xs text-slate-500">{t("alerts.panelSubtitle")}</p>
            </div>
            <div className="flex shrink-0 items-center gap-1">
              {count > 0 && (
                <button
                  type="button"
                  onClick={() => {
                    dismissAll();
                    panelRef.current?.focus();
                  }}
                  className="rounded-lg px-2 py-1 text-xs font-medium text-brand-700 hover:bg-brand-50"
                >
                  {t("alerts.dismissAll")}
                </button>
              )}
              <button
                type="button"
                onClick={() => {
                  setOpen(false);
                  buttonRef.current?.focus();
                }}
                aria-label={t("alerts.close")}
                className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
              >
                <X size={15} />
              </button>
            </div>
          </div>

          {failed.length > 0 && (
            <div
              role="status"
              className="space-y-0.5 border-b border-amber-100 bg-amber-50 px-4 py-2 text-xs text-amber-800"
            >
              {failed.map((service) => (
                <p key={service}>{t(`alerts.error.${service}` as const)}</p>
              ))}
            </div>
          )}

          <div className="max-h-[min(28rem,70vh)] overflow-y-auto px-4">
            {count > 0 ? (
              <ul className="divide-y divide-slate-100">
                {alerts.map((alert) => (
                  <AlertRow
                    key={alert.key}
                    alert={alert}
                    names={names}
                    onOpen={() => setOpen(false)}
                    onDismiss={handleDismiss}
                  />
                ))}
              </ul>
            ) : isLoading ? (
              <p className="py-8 text-center text-sm text-slate-500">{t("alerts.loading")}</p>
            ) : failed.length > 0 ? null : (
              <div className="flex flex-col items-center py-8 text-center">
                <CheckCircle2 size={26} className="text-emerald-500" />
                <p className="mt-2 text-sm font-semibold text-slate-800">{t("alerts.emptyTitle")}</p>
                <p className="mt-1 text-xs text-slate-500">{t("alerts.emptyHint")}</p>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
