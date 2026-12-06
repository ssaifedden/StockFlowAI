import { Check, Plus, RotateCcw, Save, Trash2, X } from "lucide-react";
import StatusBadge from "../../components/StatusBadge";
import { formatMoney, formatNumber } from "../../lib/format";
import { useLanguage } from "../../lib/i18n";
import type { MessageKey } from "../../lib/i18n";
import { checkConsistency, confidenceInfo, currentFieldValue, parseLineItems, updateLineItem } from "./invoiceReview";
import type { AmountCheck, ExtractedField, InvoiceLineItem, ReviewDecision } from "./invoiceReview";

/** Confidence as a percentage pill; amber below the low-confidence threshold. */
export function ConfidencePill({ confidence }: { confidence: string | null }) {
  const { t } = useLanguage();
  const info = confidenceInfo(confidence);
  if (!info) {
    return (
      <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-500">
        {t("documents.review.confidence", { confidence: t("documents.review.notAvailable") })}
      </span>
    );
  }
  return (
    <span
      title={info.low ? t("documents.review.lowConfidence") : undefined}
      className={`rounded-full px-2 py-0.5 text-xs font-semibold ${info.low ? "bg-amber-100 text-amber-800" : "bg-emerald-50 text-emerald-700"}`}
    >
      {t("documents.review.confidence", { confidence: `${info.percent}%` })}
    </span>
  );
}

const columns: Array<{ key: keyof InvoiceLineItem; label: MessageKey }> = [
  { key: "sku", label: "documents.lines.col.sku" },
  { key: "description", label: "documents.lines.col.description" },
  { key: "quantity", label: "documents.lines.col.quantity" },
  { key: "unit_price", label: "documents.lines.col.unitPrice" },
  { key: "line_total", label: "documents.lines.col.lineTotal" },
];
const numericColumns: Array<keyof InvoiceLineItem> = ["quantity", "unit_price", "line_total"];
const blankLine: InvoiceLineItem = { sku: "", description: "", quantity: "1", unit_price: "0.00", line_total: "0.00" };

interface Props {
  field: ExtractedField;
  currency: string;
  totals: { totalHt: unknown; totalTax: unknown; totalAmount: unknown };
  /** Unsaved edits for this field, or undefined when untouched. */
  edits: InvoiceLineItem[] | undefined;
  onEdit: (items: InvoiceLineItem[] | undefined) => void;
  onReview: (decision: ReviewDecision, value?: InvoiceLineItem[]) => void;
  busy: boolean;
}

/** Editable table for the OCR `line_items` field, reviewed as a whole (accept / save corrections / reject). */
export default function InvoiceLinesReview({ field, currency, totals, edits, onEdit, onReview, busy }: Props) {
  const { t } = useLanguage();
  const pending = field.review_status === "PENDING";
  const original = parseLineItems(field.value);
  const shown = pending ? (edits ?? original) : parseLineItems(currentFieldValue(field));
  const consistency = checkConsistency({ lineItems: shown, ...totals });
  const money = (value: number | string) => formatMoney(value, currency);

  const checkRow = (check: AmountCheck | null, label: string) =>
    check && (
      <p
        className={`rounded-lg px-2.5 py-1.5 text-xs font-medium ${check.ok ? "bg-emerald-50 text-emerald-800" : "bg-amber-50 text-amber-800"}`}
      >
        {label} ·{" "}
        {check.ok
          ? t("documents.lines.check.ok")
          : t("documents.lines.check.diff", {
              diff: `${check.difference > 0 ? "+" : ""}${money(check.difference)}`,
            })}
      </p>
    );

  return (
    <div className="py-4">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-start">
        <div className="min-w-0">
          <p className="text-sm font-semibold text-slate-800">
            {t("documents.field.line_items")}{" "}
            <span className="ms-1 text-xs font-normal text-slate-500">
              {t("documents.lines.count", { count: shown.length })}
            </span>
          </p>
          <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-slate-400">
            <ConfidencePill confidence={field.confidence} />
            <StatusBadge status={field.review_status}>
              {t(`documents.status.${field.review_status}` as MessageKey)}
            </StatusBadge>
          </div>
        </div>
        {pending && (
          <div className="flex shrink-0 flex-wrap gap-2">
            <button
              type="button"
              disabled={busy || edits !== undefined}
              onClick={() => onReview("ACCEPTED")}
              className="btn-secondary"
            >
              <Check size={14} /> {t("documents.review.accept")}
            </button>
            <button
              type="button"
              disabled={busy || edits === undefined}
              onClick={() => onReview("CORRECTED", edits)}
              className="btn-secondary"
            >
              <Save size={14} /> {t("documents.lines.save")}
            </button>
            <button type="button" disabled={busy} onClick={() => onReview("REJECTED")} className="btn-secondary">
              <X size={14} /> {t("documents.review.reject")}
            </button>
          </div>
        )}
      </div>

      {shown.length === 0 && !pending ? (
        <p className="mt-3 text-sm text-slate-500">{t("documents.lines.empty")}</p>
      ) : (
        <div className="mt-3 overflow-x-auto rounded-xl border border-slate-200">
          <table className="w-full min-w-[640px] text-sm">
            <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
              <tr>
                {columns.map((column) => (
                  <th
                    key={column.key}
                    className={`px-3 py-2 ${numericColumns.includes(column.key) ? "text-end" : "text-start"}`}
                  >
                    {t(column.label)}
                  </th>
                ))}
                {pending && (
                  <th className="w-10 px-2 py-2">
                    <span className="sr-only">{t("common.actions")}</span>
                  </th>
                )}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {shown.length === 0 && (
                <tr>
                  <td colSpan={columns.length + 1} className="px-3 py-3 text-sm text-slate-500">
                    {t("documents.lines.empty")}
                  </td>
                </tr>
              )}
              {shown.map((item, index) => (
                <tr key={index}>
                  {columns.map((column) => {
                    const numeric = numericColumns.includes(column.key);
                    return (
                      <td key={column.key} className={`px-2 py-1.5 ${numeric ? "text-end" : "text-start"}`}>
                        {pending ? (
                          <input
                            value={item[column.key]}
                            inputMode={numeric ? "decimal" : undefined}
                            aria-label={`${t(column.label)} ${index + 1}`}
                            onChange={(event) => onEdit(updateLineItem(shown, index, column.key, event.target.value))}
                            className={`w-full rounded-md border border-slate-200 px-2 py-1 text-sm text-slate-700 ${numeric ? "text-end" : "text-start"} ${column.key === "description" ? "min-w-[12rem]" : ""}`}
                          />
                        ) : column.key === "unit_price" || column.key === "line_total" ? (
                          money(item[column.key])
                        ) : column.key === "quantity" ? (
                          formatNumber(item.quantity)
                        ) : (
                          <span className="text-slate-700">{item[column.key] || "—"}</span>
                        )}
                      </td>
                    );
                  })}
                  {pending && (
                    <td className="px-2 py-1.5 text-end">
                      <button
                        type="button"
                        title={t("documents.lines.removeRow", { line: index + 1 })}
                        aria-label={t("documents.lines.removeRow", { line: index + 1 })}
                        onClick={() => onEdit(shown.filter((_, position) => position !== index))}
                        className="rounded-md p-1.5 text-slate-400 hover:bg-rose-50 hover:text-rose-700"
                      >
                        <Trash2 size={14} />
                      </button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {pending && (
        <div className="mt-2 flex flex-wrap items-center gap-3">
          <button
            type="button"
            onClick={() => onEdit([...shown, { ...blankLine }])}
            className="text-xs font-semibold text-brand-700 underline"
          >
            <Plus size={12} className="me-1 inline" />
            {t("documents.lines.addRow")}
          </button>
          {edits !== undefined && (
            <>
              <span className="text-xs text-amber-700">{t("documents.lines.edited")}</span>
              <button
                type="button"
                onClick={() => onEdit(undefined)}
                className="text-xs font-semibold text-slate-600 underline"
              >
                <RotateCcw size={12} className="me-1 inline" />
                {t("documents.lines.reset")}
              </button>
            </>
          )}
        </div>
      )}

      {(consistency.linesVsHt || consistency.htPlusTaxVsTotal) && (
        <div className="mt-3 flex flex-col gap-1.5 sm:flex-row sm:flex-wrap">
          {checkRow(
            consistency.linesVsHt,
            consistency.linesVsHt
              ? t("documents.lines.check.linesVsHt", {
                  lines: money(consistency.linesVsHt.actual),
                  ht: money(consistency.linesVsHt.expected),
                })
              : "",
          )}
          {checkRow(
            consistency.htPlusTaxVsTotal,
            consistency.htPlusTaxVsTotal
              ? t("documents.lines.check.htTaxVsTotal", {
                  sum: money(consistency.htPlusTaxVsTotal.actual),
                  total: money(consistency.htPlusTaxVsTotal.expected),
                })
              : "",
          )}
        </div>
      )}

      {field.evidence && (
        <details className="mt-3 text-xs text-slate-500">
          <summary className="cursor-pointer">{t("documents.review.evidence", { evidence: "" }).trim()}</summary>
          <pre className="mt-1 max-h-40 overflow-auto whitespace-pre-wrap break-words text-slate-500">
            {field.evidence}
          </pre>
        </details>
      )}
    </div>
  );
}
