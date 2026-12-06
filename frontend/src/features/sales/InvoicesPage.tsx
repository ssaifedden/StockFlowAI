import { useState } from "react";
import type { FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import axios from "axios";
import { Download, Eye, FileText, Plus, X } from "lucide-react";
import { erpApi } from "../../lib/erpApi";
import { queryKeys } from "../../lib/queryKeys";
import { apiErrorMessage as errorMessage } from "../../lib/errors";
import { formatMoney, formatNumber } from "../../lib/format";
import { useLanguage } from "../../lib/i18n";
import type { MessageKey } from "../../lib/i18n";

interface InvoiceItem {
  product_id: number;
  product_name: string;
  sku: string;
  quantity: string;
  unit_price: string;
  subtotal: string;
  tax_rate: string;
  tax_amount: string;
}
interface TaxGroup {
  rate: string;
  base: string;
  tax: string;
}
interface Invoice {
  id: number;
  order_id: number;
  invoice_number: string;
  status: string;
  currency: string;
  customer_id: number;
  customer_name: string;
  customer_email: string;
  issue_date: string;
  due_date: string | null;
  subtotal: string;
  discount: string;
  tax_total: string;
  total: string;
  amount_paid: string;
  outstanding_balance: string;
  items: InvoiceItem[];
  tax_breakdown: TaxGroup[];
}
type PaymentForm = { amount: string; method: string; reference: string };

const STATUSES = ["ISSUED", "PARTIALLY_PAID", "PAID", "VOID"] as const;
const METHODS = ["CASH", "BANK_TRANSFER", "CARD", "CHEQUE", "OTHER"] as const;

function rateLabel(rate: string): string {
  return `${formatNumber(rate)} %`;
}

export default function InvoicesPage() {
  const { t } = useLanguage();
  const client = useQueryClient();
  const [statusFilter, setStatusFilter] = useState("all");
  const [selectedInvoice, setSelectedInvoice] = useState<Invoice | null>(null);
  const [paymentInvoice, setPaymentInvoice] = useState<Invoice | null>(null);
  const [paymentForm, setPaymentForm] = useState<PaymentForm>({ amount: "", method: "BANK_TRANSFER", reference: "" });
  const [paymentError, setPaymentError] = useState("");
  const [voidInvoice, setVoidInvoice] = useState<Invoice | null>(null);
  const [voidReason, setVoidReason] = useState("");
  const [voidError, setVoidError] = useState("");
  const [pdfError, setPdfError] = useState("");
  const [pdfNotice, setPdfNotice] = useState("");
  const statusLabel = (status: string) => t(`status.${status}` as MessageKey);

  const query = useQuery({
    queryKey: queryKeys.sales.invoices({ status: statusFilter }),
    queryFn: () => erpApi.sales.invoices.list<Invoice[]>({ status: statusFilter === "all" ? undefined : statusFilter }),
  });
  const invoices = query.data ?? [];

  const paymentMutation = useMutation({
    mutationFn: () =>
      erpApi.sales.invoices.createPayment(paymentInvoice!.id, {
        amount: paymentForm.amount,
        method: paymentForm.method,
        reference: paymentForm.reference.trim(),
        idempotency_key: crypto.randomUUID(),
      }),
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: queryKeys.sales.all });
      setPaymentInvoice(null);
      setPaymentError("");
    },
    onError: (error) => setPaymentError(errorMessage(error)),
  });
  const voidMutation = useMutation({
    mutationFn: () =>
      erpApi.sales.invoices.void<Invoice, { reason: string }>(voidInvoice!.id, { reason: voidReason.trim() }),
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: queryKeys.sales.all });
      setVoidInvoice(null);
      setVoidReason("");
      setVoidError("");
    },
    onError: (error) => setVoidError(errorMessage(error)),
  });
  const pdfMutation = useMutation({
    mutationFn: (invoice: Invoice) => erpApi.sales.invoices.pdf(invoice.id),
    onSuccess: (blob, invoice) => {
      if (!(blob instanceof Blob) || blob.size === 0) {
        setPdfError(t("invoices.pdfEmpty"));
        return;
      }
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      const fileName = invoice.invoice_number.replace(/[^a-zA-Z0-9._-]/g, "_") + ".pdf";
      link.download = fileName;
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1500);
      setPdfError("");
      setPdfNotice(t("invoices.pdfReady", { name: fileName }));
    },
    onError: async (error) => {
      let message = errorMessage(error);
      const data = axios.isAxiosError(error) ? error.response?.data : undefined;
      if (data instanceof Blob) {
        try {
          const parsed = JSON.parse(await data.text()) as { detail?: unknown };
          if (typeof parsed.detail === "string") message = parsed.detail;
        } catch {
          /* Keep the readable fallback message. */
        }
      }
      setPdfError(message);
      setPdfNotice("");
    },
  });

  function downloadPdf(invoice: Invoice) {
    setPdfError("");
    setPdfNotice("");
    pdfMutation.mutate(invoice);
  }

  function submitPayment(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPaymentError("");
    const amount = Number(paymentForm.amount);
    if (!Number.isFinite(amount) || amount <= 0 || !Number.isInteger(Math.round(amount * 100 * 1e6) / 1e6)) {
      setPaymentError(t("invoices.amountInvalid"));
      return;
    }
    if (amount > Number(paymentInvoice?.outstanding_balance)) {
      setPaymentError(t("invoices.amountTooHigh"));
      return;
    }
    paymentMutation.mutate();
  }

  function submitVoid(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setVoidError("");
    if (!voidReason.trim()) {
      setVoidError(t("invoices.reasonRequired"));
      return;
    }
    voidMutation.mutate();
  }

  const totalsRow = (label: string, value: string, className = "text-slate-600") => (
    <div className={`flex justify-between gap-4 ${className}`}>
      <span>{label}</span>
      <span className="tabular-nums">{value}</span>
    </div>
  );

  return (
    <div className="space-y-6">
      <div>
        <p className="text-sm font-medium text-slate-500">{t("invoices.kicker")}</p>
        <h1 className="mt-1 text-2xl font-semibold tracking-tight text-slate-950">{t("invoices.title")}</h1>
        <p className="mt-1 text-sm text-slate-500">{t("invoices.subtitle")}</p>
      </div>
      <section className="grid gap-4 sm:grid-cols-3">
        <article className="card p-5">
          <p className="text-sm text-slate-500">{t("invoices.loaded")}</p>
          <p className="mt-3 text-2xl font-semibold text-slate-950">{formatNumber(invoices.length)}</p>
        </article>
        <article className="card p-5">
          <p className="text-sm text-slate-500">{t("invoices.outstandingTotal")}</p>
          <p className="mt-3 text-2xl font-semibold text-amber-600">
            {formatMoney(invoices.reduce((sum, invoice) => sum + Number(invoice.outstanding_balance), 0))}
          </p>
        </article>
        <article className="card p-5">
          <p className="text-sm text-slate-500">{t("invoices.paidCount")}</p>
          <p className="mt-3 text-2xl font-semibold text-emerald-600">
            {formatNumber(invoices.filter((invoice) => invoice.status === "PAID").length)}
          </p>
        </article>
      </section>
      {query.error && (
        <p role="alert" className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
          {errorMessage(query.error)}
        </p>
      )}
      {pdfError && !selectedInvoice && (
        <p role="alert" className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
          {pdfError}
        </p>
      )}
      {pdfNotice && !selectedInvoice && (
        <p role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-700">
          {pdfNotice}
        </p>
      )}
      <section className="card overflow-hidden">
        <div className="flex flex-col justify-between gap-3 border-b border-slate-100 p-5 sm:flex-row sm:items-center">
          <div>
            <h2 className="font-semibold text-slate-900">{t("invoices.register")}</h2>
            <p className="mt-1 text-sm text-slate-500">{t("invoices.registerHint")}</p>
          </div>
          <select
            aria-label={t("invoices.filter")}
            value={statusFilter}
            onChange={(event) => setStatusFilter(event.target.value)}
            className="rounded-xl border border-slate-200 px-3 py-2 text-sm"
          >
            <option value="all">{t("common.allStatuses")}</option>
            {STATUSES.map((status) => (
              <option key={status} value={status}>
                {statusLabel(status)}
              </option>
            ))}
          </select>
        </div>
        {query.isLoading ? (
          <div className="p-10 text-center text-sm text-slate-500">{t("invoices.loading")}</div>
        ) : invoices.length === 0 ? (
          <div className="flex flex-col items-center p-12 text-center">
            <div className="rounded-2xl bg-brand-50 p-4 text-brand-600">
              <FileText size={27} />
            </div>
            <h2 className="mt-4 font-semibold text-slate-900">{t("invoices.empty")}</h2>
            <p className="mt-1 text-sm text-slate-500">{t("invoices.emptyHint")}</p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[900px] text-start text-sm">
              <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-5 py-3 text-start">{t("invoices.invoice")}</th>
                  <th className="px-5 py-3 text-start">{t("invoices.customer")}</th>
                  <th className="px-5 py-3 text-start">{t("invoices.issueDate")}</th>
                  <th className="px-5 py-3 text-end">{t("invoices.totalTtc")}</th>
                  <th className="px-5 py-3 text-end">{t("invoices.paid")}</th>
                  <th className="px-5 py-3 text-end">{t("invoices.outstanding")}</th>
                  <th className="px-5 py-3 text-start">{t("users.state")}</th>
                  <th className="px-5 py-3 text-end">{t("common.actions")}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {invoices.map((invoice) => (
                  <tr key={invoice.id}>
                    <td className="px-5 py-4">
                      <p className="font-semibold text-slate-800">{invoice.invoice_number}</p>
                      <p className="mt-1 text-xs text-slate-400">{t("invoices.order", { id: invoice.order_id })}</p>
                    </td>
                    <td className="px-5 py-4 text-slate-600">{invoice.customer_name}</td>
                    <td className="px-5 py-4 text-slate-500">{invoice.issue_date || "—"}</td>
                    <td className="px-5 py-4 text-end font-semibold tabular-nums">
                      {formatMoney(invoice.total, invoice.currency)}
                    </td>
                    <td className="px-5 py-4 text-end text-emerald-700 tabular-nums">
                      {formatMoney(invoice.amount_paid, invoice.currency)}
                    </td>
                    <td className="px-5 py-4 text-end font-semibold text-amber-700 tabular-nums">
                      {formatMoney(invoice.outstanding_balance, invoice.currency)}
                    </td>
                    <td className="px-5 py-4">
                      <span
                        className={`rounded-full px-2.5 py-1 text-xs font-semibold ${invoice.status === "PAID" ? "bg-emerald-50 text-emerald-700" : invoice.status === "VOID" ? "bg-slate-100 text-slate-500" : "bg-amber-50 text-amber-700"}`}
                      >
                        {statusLabel(invoice.status)}
                      </span>
                    </td>
                    <td className="px-5 py-4">
                      <div className="flex justify-end gap-1">
                        <button
                          onClick={() => setSelectedInvoice(invoice)}
                          title={t("invoices.view", { number: invoice.invoice_number })}
                          aria-label={t("invoices.view", { number: invoice.invoice_number })}
                          className="rounded-lg p-2 text-slate-500 hover:bg-slate-100"
                        >
                          <Eye size={16} />
                        </button>
                        <button
                          onClick={() => downloadPdf(invoice)}
                          disabled={pdfMutation.isPending || invoice.status === "VOID"}
                          title={t("invoices.downloadPdf")}
                          aria-label={t("invoices.downloadPdf")}
                          className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 disabled:opacity-40"
                        >
                          <Download size={16} />
                        </button>
                        {["ISSUED", "PARTIALLY_PAID"].includes(invoice.status) && (
                          <button
                            onClick={() => {
                              setPaymentInvoice(invoice);
                              setPaymentForm({
                                amount: invoice.outstanding_balance,
                                method: "BANK_TRANSFER",
                                reference: "",
                              });
                              setPaymentError("");
                            }}
                            className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs font-semibold text-brand-600 hover:bg-brand-50"
                          >
                            <Plus size={15} /> {t("invoices.payment")}
                          </button>
                        )}
                        {invoice.status === "ISSUED" && Number(invoice.amount_paid) === 0 && (
                          <button
                            onClick={() => {
                              setVoidInvoice(invoice);
                              setVoidReason("");
                              setVoidError("");
                            }}
                            className="rounded-lg px-2 py-1 text-xs font-semibold text-rose-600 hover:bg-rose-50"
                          >
                            {t("invoices.void")}
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {selectedInvoice && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-slate-950/50 p-4"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) setSelectedInvoice(null);
          }}
        >
          <section
            role="dialog"
            aria-modal="true"
            aria-labelledby="invoice-details-title"
            className="my-6 w-full max-w-3xl rounded-2xl bg-white p-6 shadow-2xl"
          >
            <div className="flex items-start justify-between gap-4">
              <div>
                <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">{t("invoices.details")}</p>
                <h2 id="invoice-details-title" className="mt-1 text-xl font-semibold text-slate-950">
                  {selectedInvoice.invoice_number}
                </h2>
                <p className="mt-1 text-sm text-slate-500">
                  {t("invoices.issuedDue", {
                    issue: selectedInvoice.issue_date || "—",
                    due: selectedInvoice.due_date || t("invoices.notSpecified"),
                  })}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setSelectedInvoice(null)}
                aria-label={t("common.close")}
                className="rounded-lg p-2 text-slate-400 hover:bg-slate-100"
              >
                <X size={18} />
              </button>
            </div>
            <div className="mt-5 grid gap-3 sm:grid-cols-3">
              <article className="rounded-xl bg-slate-50 p-4">
                <p className="text-xs text-slate-500">{t("invoices.customer")}</p>
                <p className="mt-1 font-semibold text-slate-900">{selectedInvoice.customer_name}</p>
                <p className="mt-1 break-all text-xs text-slate-500">
                  {selectedInvoice.customer_email || t("invoices.noEmail")}
                </p>
              </article>
              <article className="rounded-xl bg-slate-50 p-4">
                <p className="text-xs text-slate-500">{t("users.state")}</p>
                <p className="mt-1 font-semibold text-slate-900">{statusLabel(selectedInvoice.status)}</p>
              </article>
              <article className="rounded-xl bg-slate-50 p-4">
                <p className="text-xs text-slate-500">{t("invoices.relatedOrder")}</p>
                <p className="mt-1 font-semibold text-slate-900">#{selectedInvoice.order_id}</p>
              </article>
            </div>
            <div className="mt-6">
              <h3 className="font-semibold text-slate-900">{t("invoices.items")}</h3>
              <div className="mt-3 overflow-x-auto rounded-xl border border-slate-100">
                <table className="w-full min-w-[600px] text-start text-sm">
                  <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                    <tr>
                      <th className="px-4 py-3 text-start">{t("invoices.product")}</th>
                      <th className="px-4 py-3 text-end">{t("invoices.quantity")}</th>
                      <th className="px-4 py-3 text-end">{t("invoices.unitPrice")}</th>
                      <th className="px-4 py-3 text-end">{t("invoices.vatRate")}</th>
                      <th className="px-4 py-3 text-end">{t("invoices.lineTotal")}</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {selectedInvoice.items.map((item, index) => (
                      <tr key={`${item.product_id}-${index}`}>
                        <td className="px-4 py-3">
                          <p className="font-medium text-slate-800">
                            {item.product_name || t("invoices.productFallback", { id: item.product_id })}
                          </p>
                          <p className="text-xs text-slate-400">{item.sku}</p>
                        </td>
                        <td className="px-4 py-3 text-end tabular-nums">{formatNumber(item.quantity)}</td>
                        <td className="px-4 py-3 text-end tabular-nums">
                          {formatMoney(item.unit_price, selectedInvoice.currency)}
                        </td>
                        <td className="px-4 py-3 text-end tabular-nums text-slate-500">
                          {rateLabel(item.tax_rate ?? "0")}
                        </td>
                        <td className="px-4 py-3 text-end font-medium tabular-nums">
                          {formatMoney(item.subtotal, selectedInvoice.currency)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
            <div className="ms-auto mt-5 max-w-sm space-y-2 rounded-xl bg-slate-50 p-4 text-sm">
              {totalsRow(t("invoices.subtotal"), formatMoney(selectedInvoice.subtotal, selectedInvoice.currency))}
              {Number(selectedInvoice.discount) > 0 && (
                <>
                  {totalsRow(
                    t("invoices.discount"),
                    `− ${formatMoney(selectedInvoice.discount, selectedInvoice.currency)}`,
                  )}
                  {totalsRow(
                    t("invoices.netHt"),
                    formatMoney(
                      Number(selectedInvoice.subtotal) - Number(selectedInvoice.discount),
                      selectedInvoice.currency,
                    ),
                  )}
                </>
              )}
              {(selectedInvoice.tax_breakdown ?? []).map((group) =>
                totalsRow(
                  t("invoices.vatLine", {
                    rate: rateLabel(group.rate),
                    base: formatMoney(group.base, selectedInvoice.currency),
                  }),
                  formatMoney(group.tax, selectedInvoice.currency),
                  "text-slate-500",
                ),
              )}
              {totalsRow(t("invoices.vatTotal"), formatMoney(selectedInvoice.tax_total, selectedInvoice.currency))}
              <div className="flex justify-between gap-4 border-t border-slate-200 pt-2 font-semibold text-slate-950">
                <span>{t("invoices.totalTtc")}</span>
                <span className="tabular-nums">{formatMoney(selectedInvoice.total, selectedInvoice.currency)}</span>
              </div>
              {totalsRow(
                t("invoices.paid"),
                formatMoney(selectedInvoice.amount_paid, selectedInvoice.currency),
                "text-emerald-700",
              )}
              {totalsRow(
                t("invoices.outstanding"),
                formatMoney(selectedInvoice.outstanding_balance, selectedInvoice.currency),
                "font-semibold text-amber-700",
              )}
            </div>
            {pdfError && (
              <p role="alert" className="mt-4 rounded-lg bg-rose-50 p-3 text-sm text-rose-700">
                {pdfError}
              </p>
            )}
            {pdfNotice && (
              <p role="status" className="mt-4 rounded-lg bg-emerald-50 p-3 text-sm text-emerald-700">
                {pdfNotice}
              </p>
            )}
            <div className="mt-6 flex justify-end gap-2 border-t border-slate-100 pt-4">
              <button type="button" onClick={() => setSelectedInvoice(null)} className="btn-secondary">
                {t("common.close")}
              </button>
              <button
                type="button"
                onClick={() => downloadPdf(selectedInvoice)}
                disabled={pdfMutation.isPending || selectedInvoice.status === "VOID"}
                className="btn-primary disabled:opacity-60"
              >
                <Download size={16} /> {pdfMutation.isPending ? t("invoices.preparingPdf") : t("invoices.downloadPdf")}
              </button>
            </div>
          </section>
        </div>
      )}

      {paymentInvoice && (
        <div className="fixed inset-0 z-40 flex items-center justify-center bg-slate-950/40 p-4">
          <section
            role="dialog"
            aria-modal="true"
            aria-labelledby="payment-title"
            className="w-full max-w-md rounded-2xl bg-white p-6 shadow-2xl"
          >
            <div className="flex items-start justify-between">
              <div>
                <h2 id="payment-title" className="text-lg font-semibold text-slate-950">
                  {t("invoices.recordPayment")}
                </h2>
                <p className="mt-1 text-sm text-slate-500">
                  {t("invoices.outstandingShort", {
                    number: paymentInvoice.invoice_number,
                    amount: formatMoney(paymentInvoice.outstanding_balance, paymentInvoice.currency),
                  })}
                </p>
              </div>
              <button
                onClick={() => setPaymentInvoice(null)}
                aria-label={t("common.close")}
                className="rounded-lg p-2 text-slate-400 hover:bg-slate-100"
              >
                <X size={18} />
              </button>
            </div>
            <form onSubmit={submitPayment} className="mt-5 space-y-4">
              <label className="block text-sm font-medium text-slate-700">
                {t("invoices.amount")}
                <input
                  required
                  type="number"
                  min="0.01"
                  step="0.01"
                  max={paymentInvoice.outstanding_balance}
                  value={paymentForm.amount}
                  onChange={(event) => setPaymentForm({ ...paymentForm, amount: event.target.value })}
                  className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5"
                />
              </label>
              <label className="block text-sm font-medium text-slate-700">
                {t("invoices.method")}
                <select
                  value={paymentForm.method}
                  onChange={(event) => setPaymentForm({ ...paymentForm, method: event.target.value })}
                  className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5"
                >
                  {METHODS.map((method) => (
                    <option key={method} value={method}>
                      {t(`method.${method}` as MessageKey)}
                    </option>
                  ))}
                </select>
              </label>
              <label className="block text-sm font-medium text-slate-700">
                {t("invoices.reference")} <span className="font-normal text-slate-400">{t("common.optional")}</span>
                <input
                  maxLength={100}
                  value={paymentForm.reference}
                  onChange={(event) => setPaymentForm({ ...paymentForm, reference: event.target.value })}
                  className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5"
                />
              </label>
              {paymentError && (
                <p role="alert" className="rounded-lg bg-rose-50 p-3 text-sm text-rose-700">
                  {paymentError}
                </p>
              )}
              <div className="flex justify-end gap-3 border-t border-slate-100 pt-4">
                <button type="button" onClick={() => setPaymentInvoice(null)} className="btn-secondary">
                  {t("common.cancel")}
                </button>
                <button type="submit" disabled={paymentMutation.isPending} className="btn-primary">
                  {paymentMutation.isPending ? t("common.saving") : t("invoices.recordPayment")}
                </button>
              </div>
            </form>
          </section>
        </div>
      )}

      {voidInvoice && (
        <div className="fixed inset-0 z-40 flex items-center justify-center bg-slate-950/40 p-4">
          <section
            role="dialog"
            aria-modal="true"
            aria-labelledby="void-title"
            className="w-full max-w-md rounded-2xl bg-white p-6 shadow-2xl"
          >
            <h2 id="void-title" className="text-lg font-semibold text-slate-950">
              {t("invoices.voidTitle", { number: voidInvoice.invoice_number })}
            </h2>
            <p className="mt-1 text-sm text-slate-500">{t("invoices.voidHint")}</p>
            <form onSubmit={submitVoid} className="mt-5 space-y-4">
              <label className="block text-sm font-medium text-slate-700">
                {t("invoices.reason")}
                <textarea
                  required
                  maxLength={1000}
                  rows={3}
                  value={voidReason}
                  onChange={(event) => setVoidReason(event.target.value)}
                  className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5"
                />
              </label>
              {voidError && (
                <p role="alert" className="rounded-lg bg-rose-50 p-3 text-sm text-rose-700">
                  {voidError}
                </p>
              )}
              <div className="flex justify-end gap-3 border-t border-slate-100 pt-4">
                <button type="button" onClick={() => setVoidInvoice(null)} className="btn-secondary">
                  {t("common.cancel")}
                </button>
                <button
                  type="submit"
                  disabled={voidMutation.isPending}
                  className="btn-primary bg-rose-600 hover:bg-rose-700"
                >
                  {voidMutation.isPending ? t("invoices.voiding") : t("invoices.confirmVoid")}
                </button>
              </div>
            </form>
          </section>
        </div>
      )}
    </div>
  );
}
