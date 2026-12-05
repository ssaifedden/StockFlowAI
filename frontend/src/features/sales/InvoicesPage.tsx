import { useState } from "react";
import type { FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import axios from "axios";
import { Download, Eye, FileText, Plus, X } from "lucide-react";
import { erpApi } from "../../lib/erpApi";
import { queryKeys } from "../../lib/queryKeys";
import { apiErrorMessage as errorMessage } from "../../lib/errors";

interface InvoiceItem {
  product_id: number;
  product_name: string;
  sku: string;
  quantity: string;
  unit_price: string;
  subtotal: string;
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
}
type PaymentForm = { amount: string; method: string; reference: string };

export default function InvoicesPage() {
  const client = useQueryClient();
  const [statusFilter, setStatusFilter] = useState("all");
  const [selectedInvoice, setSelectedInvoice] = useState<Invoice | null>(null);
  const [paymentInvoice, setPaymentInvoice] = useState<Invoice | null>(null);
  const [paymentForm, setPaymentForm] = useState<PaymentForm>({ amount: "", method: "CASH", reference: "" });
  const [paymentError, setPaymentError] = useState("");
  const [voidInvoice, setVoidInvoice] = useState<Invoice | null>(null);
  const [voidReason, setVoidReason] = useState("");
  const [voidError, setVoidError] = useState("");
  const [pdfError, setPdfError] = useState("");
  const [pdfNotice, setPdfNotice] = useState("");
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
      setPaymentForm({ amount: "", method: "CASH", reference: "" });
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
        setPdfError("The PDF response was empty. Please try again.");
        return;
      }
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      const safeName = invoice.invoice_number.replace(/[^a-zA-Z0-9._-]/g, "_");
      a.download = safeName + ".pdf";
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1500);
      setPdfError("");
      setPdfNotice(`${invoice.invoice_number}.pdf is ready.`);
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
    if (!Number.isFinite(amount) || amount <= 0 || !Number.isInteger(amount * 100)) {
      setPaymentError("Enter a positive amount with at most two decimal places.");
      return;
    }
    if (amount > Number(paymentInvoice?.outstanding_balance)) {
      setPaymentError("Payment cannot exceed the outstanding balance.");
      return;
    }
    paymentMutation.mutate();
  }
  function submitVoid(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setVoidError("");
    if (!voidReason.trim()) {
      setVoidError("A reason is required to void an invoice.");
      return;
    }
    voidMutation.mutate();
  }

  return (
    <div className="space-y-6">
      <div>
        <p className="text-sm font-medium text-slate-500">Accounts receivable</p>
        <h1 className="mt-1 text-2xl font-semibold tracking-tight text-slate-950">Invoices & payments</h1>
        <p className="mt-1 text-sm text-slate-500">
          Review issued invoices, record receipts, and preserve financial history.
        </p>
      </div>
      <section className="grid gap-4 sm:grid-cols-3">
        <article className="card p-5">
          <p className="text-sm text-slate-500">Invoices loaded</p>
          <p className="mt-3 text-2xl font-semibold text-slate-950">{invoices.length}</p>
        </article>
        <article className="card p-5">
          <p className="text-sm text-slate-500">Outstanding balance</p>
          <p className="mt-3 text-2xl font-semibold text-amber-600">
            {invoices
              .reduce((sum, i) => sum + Number(i.outstanding_balance), 0)
              .toLocaleString(undefined, { style: "currency", currency: "MAD" })}
          </p>
        </article>
        <article className="card p-5">
          <p className="text-sm text-slate-500">Paid invoices</p>
          <p className="mt-3 text-2xl font-semibold text-emerald-600">
            {invoices.filter((i) => i.status === "PAID").length}
          </p>
        </article>
      </section>
      {query.error && (
        <p role="alert" className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
          {errorMessage(query.error)}
        </p>
      )}
      {pdfError && (
        <p role="alert" className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
          {pdfError}
        </p>
      )}
      {pdfNotice && (
        <p role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-700">
          {pdfNotice}
        </p>
      )}
      <section className="card overflow-hidden">
        <div className="flex flex-col justify-between gap-3 border-b border-slate-100 p-5 sm:flex-row sm:items-center">
          <div>
            <h2 className="font-semibold text-slate-900">Invoice register</h2>
            <p className="mt-1 text-sm text-slate-500">Up to 200 most recent company invoices.</p>
          </div>
          <select
            aria-label="Filter invoice status"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-xl border border-slate-200 px-3 py-2 text-sm"
          >
            <option value="all">All statuses</option>
            {["ISSUED", "PARTIALLY_PAID", "PAID", "VOID"].map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
        </div>
        {query.isLoading ? (
          <div className="p-10 text-center text-sm text-slate-500">Loading invoices…</div>
        ) : invoices.length === 0 ? (
          <div className="flex flex-col items-center p-12 text-center">
            <div className="rounded-2xl bg-brand-50 p-4 text-brand-600">
              <FileText size={27} />
            </div>
            <h2 className="mt-4 font-semibold text-slate-900">No invoices yet</h2>
            <p className="mt-1 text-sm text-slate-500">
              Confirm a sales order, then issue an invoice from the Sales page.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[900px] text-left text-sm">
              <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-5 py-3">Invoice</th>
                  <th className="px-5 py-3">Customer</th>
                  <th className="px-5 py-3">Issue date</th>
                  <th className="px-5 py-3">Total</th>
                  <th className="px-5 py-3">Paid</th>
                  <th className="px-5 py-3">Outstanding</th>
                  <th className="px-5 py-3">Status</th>
                  <th className="px-5 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {invoices.map((invoice) => (
                  <tr key={invoice.id}>
                    <td className="px-5 py-4">
                      <p className="font-semibold text-slate-800">{invoice.invoice_number}</p>
                      <p className="mt-1 text-xs text-slate-400">Order #{invoice.order_id}</p>
                    </td>
                    <td className="px-5 py-4 text-slate-600">{invoice.customer_name}</td>
                    <td className="px-5 py-4 text-slate-500">{invoice.issue_date || "—"}</td>
                    <td className="px-5 py-4 font-semibold">
                      {Number(invoice.total).toLocaleString(undefined, { style: "currency", currency: "MAD" })}
                    </td>
                    <td className="px-5 py-4 text-emerald-700">
                      {Number(invoice.amount_paid).toLocaleString(undefined, { style: "currency", currency: "MAD" })}
                    </td>
                    <td className="px-5 py-4 font-semibold text-amber-700">
                      {Number(invoice.outstanding_balance).toLocaleString(undefined, {
                        style: "currency",
                        currency: "MAD",
                      })}
                    </td>
                    <td className="px-5 py-4">
                      <span
                        className={`rounded-full px-2.5 py-1 text-xs font-semibold ${invoice.status === "PAID" ? "bg-emerald-50 text-emerald-700" : invoice.status === "VOID" ? "bg-slate-100 text-slate-500" : "bg-amber-50 text-amber-700"}`}
                      >
                        {invoice.status.replaceAll("_", " ")}
                      </span>
                    </td>
                    <td className="px-5 py-4">
                      <div className="flex justify-end gap-1">
                        <button
                          onClick={() => setSelectedInvoice(invoice)}
                          title="View invoice details"
                          aria-label={`View ${invoice.invoice_number} details`}
                          className="rounded-lg p-2 text-slate-500 hover:bg-slate-100"
                        >
                          <Eye size={16} />
                        </button>
                        <button
                          onClick={() => downloadPdf(invoice)}
                          disabled={pdfMutation.isPending}
                          title="Download PDF"
                          className="rounded-lg p-2 text-slate-500 hover:bg-slate-100"
                        >
                          <Download size={16} />
                        </button>
                        {["ISSUED", "PARTIALLY_PAID"].includes(invoice.status) && (
                          <button
                            onClick={() => {
                              setPaymentInvoice(invoice);
                              setPaymentForm({ amount: invoice.outstanding_balance, method: "CASH", reference: "" });
                              setPaymentError("");
                            }}
                            title="Record payment"
                            className="rounded-lg px-2 py-1 text-xs font-semibold text-brand-600 hover:bg-brand-50"
                          >
                            <Plus size={15} /> Payment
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
                            Void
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
                <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">Invoice details</p>
                <h2 id="invoice-details-title" className="mt-1 text-xl font-semibold text-slate-950">
                  {selectedInvoice.invoice_number}
                </h2>
                <p className="mt-1 text-sm text-slate-500">
                  Issued {selectedInvoice.issue_date || "—"} · Due {selectedInvoice.due_date || "Not specified"}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setSelectedInvoice(null)}
                aria-label="Close invoice details"
                className="rounded-lg p-2 text-slate-400 hover:bg-slate-100"
              >
                <X size={18} />
              </button>
            </div>
            <div className="mt-5 grid gap-3 sm:grid-cols-3">
              <article className="rounded-xl bg-slate-50 p-4">
                <p className="text-xs text-slate-500">Customer</p>
                <p className="mt-1 font-semibold text-slate-900">{selectedInvoice.customer_name}</p>
                <p className="mt-1 break-all text-xs text-slate-500">
                  {selectedInvoice.customer_email || "No email available"}
                </p>
              </article>
              <article className="rounded-xl bg-slate-50 p-4">
                <p className="text-xs text-slate-500">Status</p>
                <p className="mt-1 font-semibold text-slate-900">{selectedInvoice.status.replaceAll("_", " ")}</p>
              </article>
              <article className="rounded-xl bg-slate-50 p-4">
                <p className="text-xs text-slate-500">Related order</p>
                <p className="mt-1 font-semibold text-slate-900">#{selectedInvoice.order_id}</p>
              </article>
            </div>
            <div className="mt-6">
              <h3 className="font-semibold text-slate-900">Invoice items</h3>
              <div className="mt-3 overflow-x-auto rounded-xl border border-slate-100">
                <table className="w-full min-w-[520px] text-left text-sm">
                  <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                    <tr>
                      <th className="px-4 py-3">Product</th>
                      <th className="px-4 py-3 text-right">Quantity</th>
                      <th className="px-4 py-3 text-right">Unit price</th>
                      <th className="px-4 py-3 text-right">Subtotal</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {selectedInvoice.items.map((item, index) => (
                      <tr key={item.product_id + "-" + index}>
                        <td className="px-4 py-3">
                          <p className="font-medium text-slate-800">
                            {item.product_name || "Product #" + item.product_id}
                          </p>
                          <p className="text-xs text-slate-400">{item.sku}</p>
                        </td>
                        <td className="px-4 py-3 text-right tabular-nums">{Number(item.quantity).toLocaleString()}</td>
                        <td className="px-4 py-3 text-right tabular-nums">
                          {Number(item.unit_price).toLocaleString(undefined, {
                            style: "currency",
                            currency: selectedInvoice.currency || "MAD",
                          })}
                        </td>
                        <td className="px-4 py-3 text-right font-medium tabular-nums">
                          {Number(item.subtotal).toLocaleString(undefined, {
                            style: "currency",
                            currency: selectedInvoice.currency || "MAD",
                          })}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
            <div className="mt-5 ml-auto max-w-xs space-y-2 rounded-xl bg-slate-50 p-4 text-sm">
              <div className="flex justify-between text-slate-600">
                <span>Subtotal</span>
                <span>
                  {Number(selectedInvoice.subtotal).toLocaleString(undefined, {
                    style: "currency",
                    currency: selectedInvoice.currency || "MAD",
                  })}
                </span>
              </div>
              <div className="flex justify-between text-slate-600">
                <span>Discount</span>
                <span>
                  −
                  {Number(selectedInvoice.discount).toLocaleString(undefined, {
                    style: "currency",
                    currency: selectedInvoice.currency || "MAD",
                  })}
                </span>
              </div>
              <div className="flex justify-between text-slate-600">
                <span>Tax recorded</span>
                <span>
                  {Number(selectedInvoice.tax_total).toLocaleString(undefined, {
                    style: "currency",
                    currency: selectedInvoice.currency || "MAD",
                  })}
                </span>
              </div>
              <div className="flex justify-between border-t border-slate-200 pt-2 font-semibold text-slate-950">
                <span>Total</span>
                <span>
                  {Number(selectedInvoice.total).toLocaleString(undefined, {
                    style: "currency",
                    currency: selectedInvoice.currency || "MAD",
                  })}
                </span>
              </div>
              <div className="flex justify-between text-emerald-700">
                <span>Paid</span>
                <span>
                  {Number(selectedInvoice.amount_paid).toLocaleString(undefined, {
                    style: "currency",
                    currency: selectedInvoice.currency || "MAD",
                  })}
                </span>
              </div>
              <div className="flex justify-between font-semibold text-amber-700">
                <span>Outstanding</span>
                <span>
                  {Number(selectedInvoice.outstanding_balance).toLocaleString(undefined, {
                    style: "currency",
                    currency: selectedInvoice.currency || "MAD",
                  })}
                </span>
              </div>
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
                Close
              </button>
              <button
                type="button"
                onClick={() => downloadPdf(selectedInvoice)}
                disabled={pdfMutation.isPending}
                className="btn-primary disabled:opacity-60"
              >
                <Download size={16} /> {pdfMutation.isPending ? "Preparing PDF…" : "Download PDF"}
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
                  Record payment
                </h2>
                <p className="mt-1 text-sm text-slate-500">
                  {paymentInvoice.invoice_number} · Outstanding {paymentInvoice.outstanding_balance} MAD
                </p>
              </div>
              <button
                onClick={() => setPaymentInvoice(null)}
                aria-label="Close"
                className="rounded-lg p-2 text-slate-400 hover:bg-slate-100"
              >
                <X size={18} />
              </button>
            </div>
            <form onSubmit={submitPayment} className="mt-5 space-y-4">
              <label className="block text-sm font-medium text-slate-700">
                Amount (MAD)
                <input
                  required
                  type="number"
                  min="0.01"
                  step="0.01"
                  max={paymentInvoice.outstanding_balance}
                  value={paymentForm.amount}
                  onChange={(e) => setPaymentForm({ ...paymentForm, amount: e.target.value })}
                  className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5"
                />
              </label>
              <label className="block text-sm font-medium text-slate-700">
                Method
                <select
                  value={paymentForm.method}
                  onChange={(e) => setPaymentForm({ ...paymentForm, method: e.target.value })}
                  className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5"
                >
                  {["CASH", "BANK_TRANSFER", "CARD", "CHEQUE", "OTHER"].map((m) => (
                    <option key={m}>{m}</option>
                  ))}
                </select>
              </label>
              <label className="block text-sm font-medium text-slate-700">
                Reference <span className="font-normal text-slate-400">(optional)</span>
                <input
                  maxLength={100}
                  value={paymentForm.reference}
                  onChange={(e) => setPaymentForm({ ...paymentForm, reference: e.target.value })}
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
                  Cancel
                </button>
                <button type="submit" disabled={paymentMutation.isPending} className="btn-primary">
                  {paymentMutation.isPending ? "Saving…" : "Record payment"}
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
              Void {voidInvoice.invoice_number}
            </h2>
            <p className="mt-1 text-sm text-slate-500">
              Only unpaid issued invoices can be voided. This action is audited.
            </p>
            <form onSubmit={submitVoid} className="mt-5 space-y-4">
              <label className="block text-sm font-medium text-slate-700">
                Reason
                <textarea
                  required
                  maxLength={1000}
                  rows={3}
                  value={voidReason}
                  onChange={(e) => setVoidReason(e.target.value)}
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
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={voidMutation.isPending}
                  className="btn-primary bg-rose-600 hover:bg-rose-700"
                >
                  {voidMutation.isPending ? "Voiding…" : "Confirm void"}
                </button>
              </div>
            </form>
          </section>
        </div>
      )}
    </div>
  );
}
