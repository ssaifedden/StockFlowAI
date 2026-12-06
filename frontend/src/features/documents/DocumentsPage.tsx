import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Archive, ArrowRight, Check, Download, FileText, Play, RefreshCw, UploadCloud, X } from "lucide-react";
import { Link } from "react-router-dom";
import { erpApi } from "../../lib/erpApi";
import { queryKeys } from "../../lib/queryKeys";
import { formatDateTime, formatNumber } from "../../lib/format";
import StatusBadge from "../../components/StatusBadge";
import { useLanguage } from "../../lib/i18n";
import type { MessageKey } from "../../lib/i18n";
import InvoiceLinesReview, { ConfidencePill } from "./InvoiceLinesReview";
import { buildDraftLines, currentFieldValue, findField, reviewedText } from "./invoiceReview";
import type { ExtractedField, InvoiceLineItem, ReviewDecision } from "./invoiceReview";

type DocumentType =
  | "SUPPLIER_INVOICE"
  | "EXPENSE_RECEIPT"
  | "DELIVERY_NOTE"
  | "CUSTOMER_PURCHASE_ORDER"
  | "CUSTOMER_INVOICE"
  | "CREDIT_NOTE"
  | "BANK_STATEMENT"
  | "OTHER";

interface DocumentRecord {
  id: string;
  document_type: DocumentType;
  original_filename: string;
  detected_content_type: string;
  size_bytes: number;
  status: "UPLOADED" | "QUEUED" | "PROCESSING" | "NEEDS_REVIEW" | "VERIFIED" | "FAILED" | "ARCHIVED";
  notes: string;
  created_at: string;
}

const documentTypes: DocumentType[] = [
  "SUPPLIER_INVOICE",
  "EXPENSE_RECEIPT",
  "DELIVERY_NOTE",
  "CUSTOMER_PURCHASE_ORDER",
  "CUSTOMER_INVOICE",
  "CREDIT_NOTE",
  "BANK_STATEMENT",
  "OTHER",
];

const knownStatuses = [
  "UPLOADED",
  "QUEUED",
  "PROCESSING",
  "NEEDS_REVIEW",
  "VERIFIED",
  "FAILED",
  "ARCHIVED",
  "REJECTED",
  "PENDING",
  "ACCEPTED",
  "CORRECTED",
];
const knownFieldKeys = [
  "supplier_ice",
  "invoice_number",
  "invoice_date",
  "order_reference",
  "total_ht",
  "total_tax",
  "total_amount",
  "currency",
  "line_items",
];

interface DraftFromDocumentResponse {
  id: number;
  purchase_order: number | null;
  lines_created?: number;
  lines_matched_to_order?: number;
}

interface DraftResult {
  lines: number;
  matched: number;
  /** Order label for the success box, or null when the draft is not linked to an order. */
  order: string | null;
}

const displayValue = (value: unknown) =>
  value === null || value === undefined ? "—" : typeof value === "string" ? value : JSON.stringify(value);

interface SupplierRecord {
  id: number;
  name: string;
  ice: string;
  email: string;
}

interface ExtractionRecord {
  id: string;
  version: number;
  status: string;
  provider_key: string;
  provider_version: string;
  error_message: string;
  raw_text: string;
  language: string;
  fields: ExtractedField[];
}

export default function DocumentsPage() {
  const { t } = useLanguage();
  const formatBytes = (bytes: number) => {
    if (bytes < 1024) return t("documents.size.bytes", { value: formatNumber(bytes) });
    if (bytes < 1024 * 1024) return t("documents.size.kb", { value: formatNumber((bytes / 1024).toFixed(1)) });
    return t("documents.size.mb", { value: formatNumber((bytes / (1024 * 1024)).toFixed(1)) });
  };
  const typeLabel = (type: string) =>
    (documentTypes as string[]).includes(type) ? t(`documents.type.${type}` as MessageKey) : type;
  const statusLabel = (status: string) =>
    knownStatuses.includes(status) ? t(`documents.status.${status}` as MessageKey) : status.replaceAll("_", " ");
  const fieldLabel = (key: string) =>
    knownFieldKeys.includes(key) ? t(`documents.field.${key}` as MessageKey) : key.replaceAll("_", " ");
  const queryClient = useQueryClient();
  const [file, setFile] = useState<File | null>(null);
  const [documentType, setDocumentType] = useState<DocumentType>("SUPPLIER_INVOICE");
  const [notes, setNotes] = useState("");
  const [message, setMessage] = useState("");
  const [selectedDocumentId, setSelectedDocumentId] = useState<string | null>(null);
  const [corrections, setCorrections] = useState<Record<string, string>>({});
  const [selectedSupplierId, setSelectedSupplierId] = useState<number | null>(null);
  const [lineEdits, setLineEdits] = useState<Record<string, InvoiceLineItem[]>>({});
  const [draftResult, setDraftResult] = useState<DraftResult | null>(null);
  const processMutation = useMutation({
    mutationFn: (id: string) => erpApi.documents.process<{ extraction_id: string }>(id),
    onSuccess: () => {
      setMessage(t("documents.msg.queued"));
      void queryClient.invalidateQueries({ queryKey: queryKeys.documents.all });
    },
    onError: () => setMessage(t("documents.msg.queueFailed")),
  });

  const extractionQuery = useQuery({
    queryKey: queryKeys.documents.extraction(selectedDocumentId ?? ""),
    queryFn: () => erpApi.documents.latestExtraction<ExtractionRecord>(selectedDocumentId!),
    enabled: Boolean(selectedDocumentId),
    retry: false,
    refetchInterval: (query) => (["QUEUED", "PROCESSING"].includes(query.state.data?.status ?? "") ? 2500 : false),
  });
  const reviewedIceField = extractionQuery.data?.fields.find(
    (field) => field.field_key === "supplier_ice" && ["ACCEPTED", "CORRECTED"].includes(field.review_status),
  );
  const supplierIce = reviewedIceField
    ? String(
        reviewedIceField.review_status === "CORRECTED"
          ? (reviewedIceField.reviewed_value ?? "")
          : (reviewedIceField.value ?? ""),
      )
    : "";
  useEffect(() => {
    setSelectedSupplierId(null);
  }, [selectedDocumentId, supplierIce]);
  useEffect(() => {
    setLineEdits({});
    setDraftResult(null);
  }, [selectedDocumentId]);
  const supplierMatchQuery = useQuery({
    queryKey: queryKeys.crm.suppliers({ search: supplierIce, source: "document-review" }),
    queryFn: () => erpApi.crm.suppliers.list<SupplierRecord[]>({ search: supplierIce }),
    enabled: supplierIce.length >= 8,
  });

  const createInvoiceDraftMutation = useMutation({
    mutationFn: () => {
      if (!selectedDocumentId || !selectedSupplierId || !extractionQuery.data)
        throw new Error(t("documents.msg.selectSupplierFirst"));
      const reviewed = Object.fromEntries(
        extractionQuery.data.fields
          .filter((field) => ["ACCEPTED", "CORRECTED"].includes(field.review_status))
          .map((field) => [field.field_key, field.review_status === "CORRECTED" ? field.reviewed_value : field.value]),
      );
      const invoiceDate = String(reviewed.invoice_date ?? "");
      const dateMatch = invoiceDate.match(/^(\d{1,2})[./-](\d{1,2})[./-](\d{4})$/);
      const normalizedDate = dateMatch
        ? `${dateMatch[3]}-${dateMatch[2].padStart(2, "0")}-${dateMatch[1].padStart(2, "0")}`
        : invoiceDate;
      const orderReference = reviewedText(extractionQuery.data.fields, "order_reference");
      const lines = buildDraftLines(extractionQuery.data.fields);
      return erpApi.purchases.supplierInvoiceDrafts
        .createFromDocument<DraftFromDocumentResponse, Record<string, unknown>>({
          source_document_id: selectedDocumentId,
          supplier_id: selectedSupplierId,
          invoice_number: String(reviewed.invoice_number ?? ""),
          invoice_date: normalizedDate,
          total: String(reviewed.total_amount ?? ""),
          currency: String(reviewed.currency ?? "MAD"),
          notes: t("documents.msg.draftNotes"),
          ...(orderReference ? { order_reference: orderReference } : {}),
          ...(lines.length > 0 ? { lines } : {}),
        })
        .then((draft) => ({ draft, orderReference, linesSent: lines.length }));
    },
    onSuccess: ({ draft, orderReference, linesSent }) => {
      setMessage(t("documents.msg.draftCreated"));
      setDraftResult({
        lines: draft.lines_created ?? linesSent,
        matched: draft.lines_matched_to_order ?? 0,
        order: draft.purchase_order === null ? null : (orderReference ?? `#${draft.purchase_order}`),
      });
      void queryClient.invalidateQueries({ queryKey: queryKeys.purchases.all });
    },
    onError: (error) => {
      const detail = (error as { response?: { data?: { detail?: string; [key: string]: unknown } } }).response?.data;
      setMessage(detail?.detail ?? t("documents.msg.draftFailed"));
    },
  });

  const reviewMutation = useMutation({
    mutationFn: ({ fieldId, decision, value }: { fieldId: string; decision: ReviewDecision; value?: unknown }) => {
      if (!selectedDocumentId || !extractionQuery.data) throw new Error(t("documents.msg.noExtractionSelected"));
      return erpApi.documents.reviewField(selectedDocumentId, extractionQuery.data.id, fieldId, {
        review_status: decision,
        ...(decision === "CORRECTED" ? { reviewed_value: value } : {}),
      });
    },
    onSuccess: (_data, variables) => {
      setLineEdits((current) => {
        const next = { ...current };
        delete next[variables.fieldId];
        return next;
      });
      if (selectedDocumentId) {
        void queryClient.invalidateQueries({ queryKey: queryKeys.documents.extraction(selectedDocumentId) });
        void queryClient.invalidateQueries({ queryKey: queryKeys.documents.all });
      }
    },
  });

  const documentsQuery = useQuery({
    queryKey: queryKeys.documents.all,
    queryFn: () => erpApi.documents.list<DocumentRecord[]>(),
  });

  const uploadMutation = useMutation({
    mutationFn: async () => {
      if (!file) throw new Error(t("documents.msg.chooseFile"));
      const body = new FormData();
      body.append("file", file);
      body.append("document_type", documentType);
      body.append("notes", notes);
      return erpApi.documents.upload<DocumentRecord>(body);
    },
    onSuccess: () => {
      setFile(null);
      setNotes("");
      setMessage(t("documents.msg.uploaded"));
      void queryClient.invalidateQueries({ queryKey: queryKeys.documents.all });
    },
    onError: (error) => {
      const detail = (error as { response?: { data?: { detail?: string; file?: string[] } } }).response?.data;
      setMessage(detail?.file?.[0] ?? detail?.detail ?? t("documents.msg.uploadFailed"));
    },
  });

  const archiveMutation = useMutation({
    mutationFn: (id: string) => erpApi.documents.archive(id),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: queryKeys.documents.all }),
  });

  async function downloadDocument(document: DocumentRecord) {
    try {
      const blob = await erpApi.documents.download(document.id);
      const url = URL.createObjectURL(blob);
      const anchor = window.document.createElement("a");
      anchor.href = url;
      anchor.download = document.original_filename;
      anchor.click();
      URL.revokeObjectURL(url);
    } catch {
      setMessage(t("documents.msg.downloadFailed"));
    }
  }

  return (
    <div className="space-y-6">
      <header className="flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
        <div>
          <p className="text-sm font-medium text-slate-500">{t("documents.eyebrow")}</p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-slate-950">{t("documents.title")}</h1>
          <p className="mt-1 max-w-2xl text-sm text-slate-500">{t("documents.subtitle")}</p>
        </div>
        <button
          type="button"
          onClick={() => void documentsQuery.refetch()}
          disabled={documentsQuery.isFetching}
          className="btn-secondary"
        >
          <RefreshCw size={14} /> {documentsQuery.isFetching ? t("common.refreshing") : t("common.refresh")}
        </button>
      </header>

      <section className="card p-5 sm:p-6">
        <div className="flex items-center gap-3">
          <span className="rounded-xl bg-brand-50 p-3 text-brand-700">
            <UploadCloud size={20} />
          </span>
          <div>
            <h2 className="font-semibold text-slate-900">{t("documents.upload.title")}</h2>
            <p className="text-sm text-slate-500">{t("documents.upload.hint")}</p>
          </div>
        </div>
        <form
          className="mt-5 grid gap-4 md:grid-cols-2"
          onSubmit={(event) => {
            event.preventDefault();
            setMessage("");
            uploadMutation.mutate();
          }}
        >
          <label className="block text-sm font-medium text-slate-700">
            {t("documents.upload.type")}
            <select
              value={documentType}
              onChange={(event) => setDocumentType(event.target.value as DocumentType)}
              className="mt-1.5 w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm"
            >
              {documentTypes.map((item) => (
                <option key={item} value={item}>
                  {typeLabel(item)}
                </option>
              ))}
            </select>
          </label>
          <label className="block text-sm font-medium text-slate-700">
            {t("documents.upload.file")}
            <input
              type="file"
              accept=".pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg"
              onChange={(event) => setFile(event.target.files?.[0] ?? null)}
              className="mt-1.5 block w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm file:me-3 file:rounded-lg file:border-0 file:bg-slate-100 file:px-3 file:py-1.5 file:text-xs file:font-semibold"
            />
          </label>
          <label className="block text-sm font-medium text-slate-700 md:col-span-2">
            {t("documents.upload.notes")} <span className="font-normal text-slate-400">{t("common.optional")}</span>
            <input
              value={notes}
              onChange={(event) => setNotes(event.target.value)}
              maxLength={500}
              placeholder={t("documents.upload.notesPlaceholder")}
              className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm"
            />
          </label>
          <div className="flex flex-wrap items-center gap-3 md:col-span-2">
            <button
              type="submit"
              disabled={!file || uploadMutation.isPending}
              className="btn-primary disabled:cursor-not-allowed disabled:opacity-50"
            >
              <UploadCloud size={16} />{" "}
              {uploadMutation.isPending ? t("documents.upload.uploading") : t("documents.upload.submit")}
            </button>
            {file && (
              <span className="text-xs text-slate-500">
                {file.name} · {formatBytes(file.size)}
              </span>
            )}
          </div>
        </form>
        {message && (
          <p role="status" className="mt-4 rounded-xl bg-slate-50 px-3 py-2 text-sm text-slate-700">
            {message}
          </p>
        )}
      </section>

      <section className="card overflow-hidden">
        <div className="border-b border-slate-100 px-5 py-4">
          <h2 className="font-semibold text-slate-900">{t("documents.inbox.title")}</h2>
          <p className="mt-1 text-xs text-slate-500">{t("documents.inbox.subtitle")}</p>
        </div>
        {documentsQuery.isLoading ? (
          <div role="status" className="p-8 text-center text-sm text-slate-500">
            {t("documents.inbox.loading")}
          </div>
        ) : documentsQuery.isError ? (
          <div role="alert" className="p-8 text-center">
            <p className="text-sm text-rose-700">{t("documents.inbox.error")}</p>
            <button
              type="button"
              onClick={() => void documentsQuery.refetch()}
              className="mt-3 text-sm font-semibold text-brand-700 underline"
            >
              {t("common.retry")}
            </button>
          </div>
        ) : (documentsQuery.data?.length ?? 0) === 0 ? (
          <div className="p-10 text-center">
            <FileText size={28} className="mx-auto text-slate-300" />
            <p className="mt-3 text-sm font-semibold text-slate-700">{t("documents.inbox.emptyTitle")}</p>
            <p className="mt-1 text-xs text-slate-500">{t("documents.inbox.emptyHint")}</p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] text-start text-sm">
              <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-5 py-3">{t("documents.col.document")}</th>
                  <th className="px-5 py-3">{t("documents.col.type")}</th>
                  <th className="px-5 py-3">{t("documents.col.size")}</th>
                  <th className="px-5 py-3">{t("documents.col.uploaded")}</th>
                  <th className="px-5 py-3">{t("documents.col.status")}</th>
                  <th className="px-5 py-3">{t("common.actions")}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {documentsQuery.data?.map((document) => (
                  <tr key={document.id}>
                    <td className="px-5 py-4">
                      <div className="flex items-center gap-2">
                        <FileText size={17} className="shrink-0 text-slate-400" />
                        <div>
                          <p className="font-medium text-slate-800">{document.original_filename}</p>
                          {document.notes && (
                            <p className="mt-0.5 max-w-xs truncate text-xs text-slate-400">{document.notes}</p>
                          )}
                        </div>
                      </div>
                    </td>
                    <td className="px-5 py-4 text-slate-600">{typeLabel(document.document_type)}</td>
                    <td className="px-5 py-4 text-slate-600">{formatBytes(document.size_bytes)}</td>
                    <td className="px-5 py-4 text-slate-600">{formatDateTime(document.created_at)}</td>
                    <td className="px-5 py-4">
                      <StatusBadge status={document.status}>{statusLabel(document.status)}</StatusBadge>
                    </td>
                    <td className="px-5 py-4">
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          title={t("documents.action.download")}
                          onClick={() => void downloadDocument(document)}
                          className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 hover:text-slate-900"
                        >
                          <Download size={16} />
                        </button>
                        {document.status !== "ARCHIVED" && (
                          <>
                            <button
                              type="button"
                              title={t("documents.action.queue")}
                              disabled={processMutation.isPending}
                              onClick={() => processMutation.mutate(document.id)}
                              className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 hover:text-slate-900"
                            >
                              <Play size={16} />
                            </button>
                            <button
                              type="button"
                              title={t("documents.action.review")}
                              onClick={() => setSelectedDocumentId(document.id)}
                              className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 hover:text-slate-900"
                            >
                              <FileText size={16} />
                            </button>
                            <button
                              type="button"
                              title={t("documents.action.archive")}
                              disabled={archiveMutation.isPending}
                              onClick={() => archiveMutation.mutate(document.id)}
                              className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 hover:text-slate-900"
                            >
                              <Archive size={16} />
                            </button>
                          </>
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

      {selectedDocumentId && (
        <section className="card p-5 sm:p-6">
          <div className="flex items-center justify-between gap-3">
            <div>
              <h2 className="font-semibold text-slate-900">{t("documents.review.title")}</h2>
              <p className="mt-1 text-xs text-slate-500">{t("documents.review.subtitle")}</p>
            </div>
            <button type="button" onClick={() => setSelectedDocumentId(null)} className="btn-secondary">
              <X size={15} /> {t("common.close")}
            </button>
          </div>
          {extractionQuery.isLoading ? (
            <p className="py-5 text-sm text-slate-500">{t("documents.review.loading")}</p>
          ) : extractionQuery.isError ? (
            <div className="py-5 text-sm text-slate-600">
              <p>{t("documents.review.none")}</p>
              <button
                type="button"
                onClick={() => void extractionQuery.refetch()}
                className="mt-2 font-semibold text-brand-700 underline"
              >
                {t("common.retry")}
              </button>
            </div>
          ) : (
            extractionQuery.data && (
              <>
                <p className="mt-4 text-sm text-slate-700">
                  {t("documents.review.version", { version: extractionQuery.data.version })} ·{" "}
                  {statusLabel(extractionQuery.data.status)} · {extractionQuery.data.provider_key}{" "}
                  {extractionQuery.data.provider_version} · {extractionQuery.data.language}
                </p>
                {extractionQuery.data.raw_text && (
                  <details className="mt-4 rounded-xl border border-slate-200 p-3">
                    <summary className="cursor-pointer text-sm font-semibold text-slate-700">
                      {t("documents.review.viewOcr")}
                    </summary>
                    <pre className="mt-3 max-h-72 overflow-auto whitespace-pre-wrap break-words text-xs text-slate-600">
                      {extractionQuery.data.raw_text}
                    </pre>
                  </details>
                )}
                {extractionQuery.data.error_message && (
                  <p role="alert" className="mt-2 text-sm text-rose-700">
                    {extractionQuery.data.error_message}
                  </p>
                )}
                {supplierIce && (
                  <div className="mt-4 rounded-xl border border-slate-200 p-3">
                    <p className="text-sm font-semibold text-slate-800">
                      {t("documents.review.supplierMatch", { ice: supplierIce })}
                    </p>
                    {supplierMatchQuery.isLoading ? (
                      <p className="mt-2 text-xs text-slate-500">{t("documents.review.searchingSuppliers")}</p>
                    ) : (supplierMatchQuery.data ?? []).length === 0 ? (
                      <p className="mt-2 text-xs text-amber-700">{t("documents.review.noSupplierMatch")}</p>
                    ) : (
                      <div className="mt-2 space-y-2">
                        {supplierMatchQuery.data?.map((supplier) => (
                          <button
                            key={supplier.id}
                            type="button"
                            onClick={() => setSelectedSupplierId(supplier.id)}
                            className={`flex w-full items-center justify-between rounded-lg border px-3 py-2 text-start text-sm ${selectedSupplierId === supplier.id ? "border-brand-400 bg-brand-50" : "border-slate-200"}`}
                          >
                            <span>
                              <span className="font-medium text-slate-800">{supplier.name}</span>
                              <span className="ms-2 text-xs text-slate-500">{supplier.ice}</span>
                            </span>
                            <span className="text-xs font-semibold text-brand-700">
                              {selectedSupplierId === supplier.id
                                ? t("documents.review.selected")
                                : t("documents.review.select")}
                            </span>
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                )}

                {extractionQuery.data.fields.length === 0 ? (
                  <p className="mt-4 text-sm text-slate-500">{t("documents.review.noFields")}</p>
                ) : (
                  <div className="mt-4 divide-y divide-slate-100">
                    {extractionQuery.data.fields.map((field) =>
                      field.field_key === "line_items" ? (
                        <InvoiceLinesReview
                          key={field.id}
                          field={field}
                          currency={String(
                            currentFieldValue(findField(extractionQuery.data!.fields, "currency")) || "MAD",
                          )}
                          totals={{
                            totalHt: currentFieldValue(findField(extractionQuery.data!.fields, "total_ht")),
                            totalTax: currentFieldValue(findField(extractionQuery.data!.fields, "total_tax")),
                            totalAmount: currentFieldValue(findField(extractionQuery.data!.fields, "total_amount")),
                          }}
                          edits={lineEdits[field.id]}
                          onEdit={(items) =>
                            setLineEdits((current) => {
                              const next = { ...current };
                              if (items === undefined) delete next[field.id];
                              else next[field.id] = items;
                              return next;
                            })
                          }
                          onReview={(decision, value) => reviewMutation.mutate({ fieldId: field.id, decision, value })}
                          busy={reviewMutation.isPending}
                        />
                      ) : (
                        <div key={field.id} className="py-4">
                          <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-start">
                            <div className="min-w-0">
                              <p className="text-sm font-semibold capitalize text-slate-800">
                                {fieldLabel(field.field_key)}
                              </p>
                              <p className="mt-1 break-words text-sm text-slate-600">{displayValue(field.value)}</p>
                              {field.review_status === "CORRECTED" && (
                                <p className="mt-1 break-words text-sm font-medium text-emerald-700">
                                  {t("documents.review.reviewedAs", { value: displayValue(field.reviewed_value) })}
                                </p>
                              )}
                              {field.evidence && (
                                <p className="mt-1 text-xs text-slate-400">
                                  {t("documents.review.evidence", { evidence: field.evidence })}
                                </p>
                              )}
                              <div className="mt-1.5 flex flex-wrap items-center gap-2">
                                <ConfidencePill confidence={field.confidence} />
                                <StatusBadge status={field.review_status}>
                                  {statusLabel(field.review_status)}
                                </StatusBadge>
                              </div>
                            </div>
                            {field.review_status === "PENDING" && (
                              <div className="flex shrink-0 flex-wrap gap-2">
                                <button
                                  type="button"
                                  disabled={reviewMutation.isPending}
                                  onClick={() => reviewMutation.mutate({ fieldId: field.id, decision: "ACCEPTED" })}
                                  className="btn-secondary"
                                >
                                  <Check size={14} /> {t("documents.review.accept")}
                                </button>
                                <button
                                  type="button"
                                  disabled={reviewMutation.isPending || !corrections[field.id]?.trim()}
                                  onClick={() =>
                                    reviewMutation.mutate({
                                      fieldId: field.id,
                                      decision: "CORRECTED",
                                      value: corrections[field.id],
                                    })
                                  }
                                  className="btn-secondary"
                                >
                                  {t("documents.review.correct")}
                                </button>
                                <button
                                  type="button"
                                  disabled={reviewMutation.isPending}
                                  onClick={() => reviewMutation.mutate({ fieldId: field.id, decision: "REJECTED" })}
                                  className="btn-secondary"
                                >
                                  <X size={14} /> {t("documents.review.reject")}
                                </button>
                              </div>
                            )}
                          </div>
                          {field.review_status === "PENDING" && (
                            <label className="mt-3 block text-xs font-medium text-slate-500">
                              {t("documents.review.correctedValue")}
                              <input
                                value={corrections[field.id] ?? ""}
                                onChange={(event) =>
                                  setCorrections((current) => ({ ...current, [field.id]: event.target.value }))
                                }
                                className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm font-normal text-slate-700"
                                placeholder={t("documents.review.correctedPlaceholder")}
                              />
                            </label>
                          )}
                        </div>
                      ),
                    )}
                  </div>
                )}
                {extractionQuery.data.status === "VERIFIED" && extractionQuery.data.fields.length > 0 && (
                  <div className="mt-5 flex flex-col gap-3 rounded-xl border border-emerald-200 bg-emerald-50 p-4 sm:flex-row sm:items-center sm:justify-between">
                    <div>
                      <p className="text-sm font-semibold text-emerald-900">{t("documents.review.readyTitle")}</p>
                      <p className="mt-1 text-xs text-emerald-800">{t("documents.review.readyHint")}</p>
                      <p className="mt-1 text-xs text-emerald-800">{t("documents.review.readyOptional")}</p>
                    </div>
                    <button
                      type="button"
                      disabled={
                        createInvoiceDraftMutation.isPending ||
                        !selectedSupplierId ||
                        !["invoice_number", "invoice_date", "total_amount"].every((key) =>
                          extractionQuery.data!.fields.some(
                            (field) =>
                              field.field_key === key && ["ACCEPTED", "CORRECTED"].includes(field.review_status),
                          ),
                        )
                      }
                      onClick={() => createInvoiceDraftMutation.mutate()}
                      className="btn-primary"
                    >
                      {createInvoiceDraftMutation.isPending
                        ? t("documents.review.creatingDraft")
                        : t("documents.review.createDraft")}
                    </button>
                  </div>
                )}
                {draftResult && (
                  <div
                    role="status"
                    className={`mt-4 flex flex-col gap-3 rounded-xl border p-4 sm:flex-row sm:items-center sm:justify-between ${draftResult.order ? "border-emerald-200 bg-emerald-50 text-emerald-900" : "border-amber-200 bg-amber-50 text-amber-900"}`}
                  >
                    <p className="text-sm font-medium">
                      {draftResult.order
                        ? t("documents.draft.linked", {
                            lines: formatNumber(draftResult.lines),
                            matched: formatNumber(draftResult.matched),
                            order: draftResult.order,
                          })
                        : t("documents.draft.notLinked", { lines: formatNumber(draftResult.lines) })}
                    </p>
                    <Link to="/purchases" className="btn-secondary shrink-0">
                      {t("documents.draft.open")} <ArrowRight size={14} className="rtl:rotate-180" />
                    </Link>
                  </div>
                )}
              </>
            )
          )}
        </section>
      )}

      <aside className="rounded-xl border border-blue-200 bg-blue-50 p-4 text-sm text-blue-900">
        <strong>{t("documents.aside.title")}</strong> {t("documents.aside.body")}
      </aside>
    </div>
  );
}
