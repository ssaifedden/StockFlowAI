import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import { AlertTriangle } from "lucide-react";
import { useLanguage } from "../lib/i18n";

export interface ConfirmOptions {
  /** Main question, already translated. */
  message: string;
  /** Label of the confirm button; defaults to "Confirm". */
  confirmLabel?: string;
  /** Red confirm button for destructive actions (archive, cancel, void). */
  danger?: boolean;
}

type Ask = (options: ConfirmOptions) => Promise<boolean>;

const ConfirmContext = createContext<Ask | null>(null);

interface Pending extends ConfirmOptions {
  resolve: (confirmed: boolean) => void;
}

/** Replaces window.confirm with an in-app, translated, RTL-aware dialog. */
export function ConfirmProvider({ children }: { children: ReactNode }) {
  const { t } = useLanguage();
  const [pending, setPending] = useState<Pending | null>(null);
  const confirmButton = useRef<HTMLButtonElement>(null);

  const ask = useCallback<Ask>((options) => new Promise<boolean>((resolve) => setPending({ ...options, resolve })), []);

  const close = useCallback(
    (confirmed: boolean) => {
      pending?.resolve(confirmed);
      setPending(null);
    },
    [pending],
  );

  useEffect(() => {
    if (!pending) return;
    confirmButton.current?.focus();
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") close(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [pending, close]);

  return (
    <ConfirmContext.Provider value={ask}>
      {children}
      {pending && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/40 p-4">
          <section
            role="alertdialog"
            aria-modal="true"
            aria-labelledby="confirm-title"
            aria-describedby="confirm-message"
            className="w-full max-w-sm rounded-2xl bg-white p-6 shadow-2xl"
          >
            <div className="flex items-start gap-3">
              <span
                className={`rounded-xl p-2.5 ${pending.danger ? "bg-rose-50 text-rose-600" : "bg-brand-50 text-brand-600"}`}
              >
                <AlertTriangle size={18} />
              </span>
              <div className="min-w-0">
                <h2 id="confirm-title" className="font-semibold text-slate-950">
                  {t("common.confirmTitle")}
                </h2>
                <p id="confirm-message" className="mt-1 text-sm text-slate-600">
                  {pending.message}
                </p>
              </div>
            </div>
            <div className="mt-6 flex justify-end gap-3">
              <button type="button" className="btn-secondary" onClick={() => close(false)}>
                {t("common.cancel")}
              </button>
              <button
                ref={confirmButton}
                type="button"
                onClick={() => close(true)}
                className={
                  pending.danger
                    ? "inline-flex items-center justify-center gap-2 rounded-xl bg-rose-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-rose-700"
                    : "btn-primary"
                }
              >
                {pending.confirmLabel ?? t("common.confirm")}
              </button>
            </div>
          </section>
        </div>
      )}
    </ConfirmContext.Provider>
  );
}

/** `const confirm = useConfirm(); if (await confirm({ message })) …` */
export function useConfirm(): Ask {
  const ask = useContext(ConfirmContext);
  if (!ask) throw new Error("useConfirm must be used inside ConfirmProvider");
  return ask;
}
