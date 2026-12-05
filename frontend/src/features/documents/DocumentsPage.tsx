import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Archive, Check, Download, FileText, Play, RefreshCw, UploadCloud, X } from "lucide-react";
import { erpApi } from "../../lib/erpApi";
import { queryKeys } from "../../lib/queryKeys";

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

const documentTypes: { value: DocumentType; label: string }[] = [
  { value: "SUPPLIER_INVOICE", label: "Supplier invoice" },
  { value: "EXPENSE_RECEIPT", label: "Expense receipt" },
  { value: "DELIVERY_NOTE", label: "Delivery note" },
  { value: "CUSTOMER_PURCHASE_ORDER", label: "Customer purchase order" },
  { value: "CUSTOMER_INVOICE", label: "Customer invoice" },
  { value: "CREDIT_NOTE", label: "Credit note" },
  { value: "BANK_STATEMENT", label: "Bank statement" },
  { value: "OTHER", label: "Other" },
];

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
  fields: Array<{
    id: string;
    field_key: string;
    value: unknown;
    confidence: string | null;
    evidence: string;
    review_status: string;
    reviewed_value: unknown;
  }>;
}

function formatBytes(bytes: number) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function formatDate(value: string) {
  return new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(new Date(value));
}

export default function DocumentsPage() {
  const queryClient = useQueryClient();
  const [file, setFile] = useState<File | null>(null);
  const [documentType, setDocumentType] = useState<DocumentType>("SUPPLIER_INVOICE");
  const [notes, setNotes] = useState("");
  const [message, setMessage] = useState("");
  const [selectedDocumentId, setSelectedDocumentId] = useState<string | null>(null);
  const [corrections, setCorrections] = useState<Record<string, string>>({});
  const [selectedSupplierId, setSelectedSupplierId] = useState<number | null>(null);
  const processMutation = useMutation({
    mutationFn: (id: string) => erpApi.documents.process<{ extraction_id: string }>(id),
    onSuccess: () => {
      setMessage("Extraction queued. Refresh the inbox to see its status.");
      void queryClient.invalidateQueries({ queryKey: queryKeys.documents.all });
    },
    onError: () => setMessage("Could not queue extraction. Check MANAGE_DOCUMENTS permission and retry."),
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
  const supplierMatchQuery = useQuery({
    queryKey: queryKeys.crm.suppliers({ search: supplierIce, source: "document-review" }),
    queryFn: () => erpApi.crm.suppliers.list<SupplierRecord[]>({ search: supplierIce }),
    enabled: supplierIce.length >= 8,
  });

  const createInvoiceDraftMutation = useMutation({
    mutationFn: () => {
      if (!selectedDocumentId || !selectedSupplierId || !extractionQuery.data)
        throw new Error("Review the invoice and select its supplier first.");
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
      return erpApi.purchases.supplierInvoiceDrafts.createFromDocument<unknown, Record<string, unknown>>({
        source_document_id: selectedDocumentId,
        supplier_id: selectedSupplierId,
        invoice_number: String(reviewed.invoice_number ?? ""),
        invoice_date: normalizedDate,
        total: String(reviewed.total_amount ?? ""),
        currency: String(reviewed.currency ?? "MAD"),
        notes: "Created from a human-reviewed supplier document. Original document remains in Document Center.",
      });
    },
    onSuccess: () => {
      setMessage("Supplier invoice draft created in Purchases. No payment or stock movement was posted.");
      void queryClient.invalidateQueries({ queryKey: queryKeys.purchases.all });
    },
    onError: (error) => {
      const detail = (error as { response?: { data?: { detail?: string; [key: string]: unknown } } }).response?.data;
      setMessage(
        detail?.detail ?? "Could not create the supplier invoice draft. Check the reviewed fields and supplier.",
      );
    },
  });

  const reviewMutation = useMutation({
    mutationFn: ({
      fieldId,
      decision,
      value,
    }: {
      fieldId: string;
      decision: "ACCEPTED" | "CORRECTED" | "REJECTED";
      value?: string;
    }) => {
      if (!selectedDocumentId || !extractionQuery.data) throw new Error("No extraction selected.");
      return erpApi.documents.reviewField(selectedDocumentId, extractionQuery.data.id, fieldId, {
        review_status: decision,
        ...(decision === "CORRECTED" ? { reviewed_value: value } : {}),
      });
    },
    onSuccess: () => {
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
      if (!file) throw new Error("Choose a PDF, PNG, or JPEG file first.");
      const body = new FormData();
      body.append("file", file);
      body.append("document_type", documentType);
      body.append("notes", notes);
      return erpApi.documents.upload<DocumentRecord>(body);
    },
    onSuccess: () => {
      setFile(null);
      setNotes("");
      setMessage("Document uploaded to your private company inbox.");
      void queryClient.invalidateQueries({ queryKey: queryKeys.documents.all });
    },
    onError: (error) => {
      const detail = (error as { response?: { data?: { detail?: string; file?: string[] } } }).response?.data;
      setMessage(detail?.file?.[0] ?? detail?.detail ?? "Upload failed. Check the file and try again.");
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
      setMessage("The document could not be downloaded. Check your access and retry.");
    }
  }

  return (
    <div className="space-y-6">
      <header className="flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
        <div>
          <p className="text-sm font-medium text-slate-500">Private document workspace</p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-slate-950">Documents</h1>
          <p className="mt-1 max-w-2xl text-sm text-slate-500">
            Upload and securely archive supplier invoices, receipts, delivery notes, and other business documents.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void documentsQuery.refetch()}
          disabled={documentsQuery.isFetching}
          className="btn-secondary"
        >
          <RefreshCw size={14} /> {documentsQuery.isFetching ? "Refreshing…" : "Refresh"}
        </button>
      </header>

      <section className="card p-5 sm:p-6">
        <div className="flex items-center gap-3">
          <span className="rounded-xl bg-brand-50 p-3 text-brand-700">
            <UploadCloud size={20} />
          </span>
          <div>
            <h2 className="font-semibold text-slate-900">Add a document</h2>
            <p className="text-sm text-slate-500">PDF, PNG, or JPEG · maximum 20 MB</p>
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
            Document type
            <select
              value={documentType}
              onChange={(event) => setDocumentType(event.target.value as DocumentType)}
              className="mt-1.5 w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm"
            >
              {documentTypes.map((item) => (
                <option key={item.value} value={item.value}>
                  {item.label}
                </option>
              ))}
            </select>
          </label>
          <label className="block text-sm font-medium text-slate-700">
            File
            <input
              type="file"
              accept=".pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg"
              onChange={(event) => setFile(event.target.files?.[0] ?? null)}
              className="mt-1.5 block w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm file:mr-3 file:rounded-lg file:border-0 file:bg-slate-100 file:px-3 file:py-1.5 file:text-xs file:font-semibold"
            />
          </label>
          <label className="block text-sm font-medium text-slate-700 md:col-span-2">
            Notes <span className="font-normal text-slate-400">(optional)</span>
            <input
              value={notes}
              onChange={(event) => setNotes(event.target.value)}
              maxLength={500}
              placeholder="Supplier name, invoice reference, or context…"
              className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm"
            />
          </label>
          <div className="flex flex-wrap items-center gap-3 md:col-span-2">
            <button
              type="submit"
              disabled={!file || uploadMutation.isPending}
              className="btn-primary disabled:cursor-not-allowed disabled:opacity-50"
            >
              <UploadCloud size={16} /> {uploadMutation.isPending ? "Uploading…" : "Upload document"}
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
          <h2 className="font-semibold text-slate-900">Company document inbox</h2>
          <p className="mt-1 text-xs text-slate-500">
            Only users with document permissions can view or manage these files.
          </p>
        </div>
        {documentsQuery.isLoading ? (
          <div role="status" className="p-8 text-center text-sm text-slate-500">
            Loading documents…
          </div>
        ) : documentsQuery.isError ? (
          <div role="alert" className="p-8 text-center">
            <p className="text-sm text-rose-700">
              Documents could not be loaded. Your account may need VIEW_DOCUMENTS permission.
            </p>
            <button
              type="button"
              onClick={() => void documentsQuery.refetch()}
              className="mt-3 text-sm font-semibold text-brand-700 underline"
            >
              Retry
            </button>
          </div>
        ) : (documentsQuery.data?.length ?? 0) === 0 ? (
          <div className="p-10 text-center">
            <FileText size={28} className="mx-auto text-slate-300" />
            <p className="mt-3 text-sm font-semibold text-slate-700">No documents yet</p>
            <p className="mt-1 text-xs text-slate-500">Uploaded files will appear here, scoped to your company.</p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] text-left text-sm">
              <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-5 py-3">Document</th>
                  <th className="px-5 py-3">Type</th>
                  <th className="px-5 py-3">Size</th>
                  <th className="px-5 py-3">Uploaded</th>
                  <th className="px-5 py-3">Status</th>
                  <th className="px-5 py-3">Actions</th>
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
                    <td className="px-5 py-4 text-slate-600">
                      {documentTypes.find((item) => item.value === document.document_type)?.label ??
                        document.document_type}
                    </td>
                    <td className="px-5 py-4 text-slate-600">{formatBytes(document.size_bytes)}</td>
                    <td className="px-5 py-4 text-slate-600">{formatDate(document.created_at)}</td>
                    <td className="px-5 py-4">
                      <span className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-600">
                        {document.status.replaceAll("_", " ")}
                      </span>
                    </td>
                    <td className="px-5 py-4">
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          title="Download original"
                          onClick={() => void downloadDocument(document)}
                          className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 hover:text-slate-900"
                        >
                          <Download size={16} />
                        </button>
                        {document.status !== "ARCHIVED" && (
                          <>
                            <button
                              type="button"
                              title="Queue extraction"
                              disabled={processMutation.isPending}
                              onClick={() => processMutation.mutate(document.id)}
                              className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 hover:text-slate-900"
                            >
                              <Play size={16} />
                            </button>
                            <button
                              type="button"
                              title="Review extraction"
                              onClick={() => setSelectedDocumentId(document.id)}
                              className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 hover:text-slate-900"
                            >
                              <FileText size={16} />
                            </button>
                            <button
                              type="button"
                              title="Archive document"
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
              <h2 className="font-semibold text-slate-900">Extraction review</h2>
              <p className="mt-1 text-xs text-slate-500">
                Verify suggested values. This does not create a purchase order.
              </p>
            </div>
            <button type="button" onClick={() => setSelectedDocumentId(null)} className="btn-secondary">
              <X size={15} /> Close
            </button>
          </div>
          {extractionQuery.isLoading ? (
            <p className="py-5 text-sm text-slate-500">Loading extraction…</p>
          ) : extractionQuery.isError ? (
            <div className="py-5 text-sm text-slate-600">
              <p>No extraction exists yet, or the worker has not finished.</p>
              <button
                type="button"
                onClick={() => void extractionQuery.refetch()}
                className="mt-2 font-semibold text-brand-700 underline"
              >
                Retry
              </button>
            </div>
          ) : (
            extractionQuery.data && (
              <>
                <p className="mt-4 text-sm text-slate-700">
                  Version {extractionQuery.data.version} · {extractionQuery.data.status.replaceAll("_", " ")} ·{" "}
                  {extractionQuery.data.provider_key} {extractionQuery.data.provider_version} ·{" "}
                  {extractionQuery.data.language}
                </p>
                {extractionQuery.data.raw_text && (
                  <details className="mt-4 rounded-xl border border-slate-200 p-3">
                    <summary className="cursor-pointer text-sm font-semibold text-slate-700">View OCR text</summary>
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
                    <p className="text-sm font-semibold text-slate-800">Supplier match · ICE {supplierIce}</p>
                    {supplierMatchQuery.isLoading ? (
                      <p className="mt-2 text-xs text-slate-500">Searching company suppliers…</p>
                    ) : (supplierMatchQuery.data ?? []).length === 0 ? (
                      <p className="mt-2 text-xs text-amber-700">
                        No active supplier matched this ICE. Verify the value or add the supplier in CRM.
                      </p>
                    ) : (
                      <div className="mt-2 space-y-2">
                        {supplierMatchQuery.data?.map((supplier) => (
                          <button
                            key={supplier.id}
                            type="button"
                            onClick={() => setSelectedSupplierId(supplier.id)}
                            className={`flex w-full items-center justify-between rounded-lg border px-3 py-2 text-left text-sm ${selectedSupplierId === supplier.id ? "border-brand-400 bg-brand-50" : "border-slate-200"}`}
                          >
                            <span>
                              <span className="font-medium text-slate-800">{supplier.name}</span>
                              <span className="ml-2 text-xs text-slate-500">{supplier.ice}</span>
                            </span>
                            <span className="text-xs font-semibold text-brand-700">
                              {selectedSupplierId === supplier.id ? "Selected" : "Select"}
                            </span>
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                )}

                {extractionQuery.data.fields.length === 0 ? (
                  <p className="mt-4 text-sm text-slate-500">No fields were extracted.</p>
                ) : (
                  <div className="mt-4 divide-y divide-slate-100">
                    {extractionQuery.data.fields.map((field) => (
                      <div key={field.id} className="py-4">
                        <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-start">
                          <div className="min-w-0">
                            <p className="text-sm font-semibold capitalize text-slate-800">
                              {field.field_key.replaceAll("_", " ")}
                            </p>
                            <p className="mt-1 break-words text-sm text-slate-600">
                              {typeof field.value === "string" ? field.value : JSON.stringify(field.value)}
                            </p>
                            {field.evidence && (
                              <p className="mt-1 text-xs text-slate-400">Evidence: {field.evidence}</p>
                            )}
                            <p className="mt-1 text-xs text-slate-400">
                              Confidence: {field.confidence ?? "n/a"} · {field.review_status}
                            </p>
                          </div>
                          {field.review_status === "PENDING" && (
                            <div className="flex shrink-0 flex-wrap gap-2">
                              <button
                                type="button"
                                disabled={reviewMutation.isPending}
                                onClick={() => reviewMutation.mutate({ fieldId: field.id, decision: "ACCEPTED" })}
                                className="btn-secondary"
                              >
                                <Check size={14} /> Accept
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
                                Correct
                              </button>
                              <button
                                type="button"
                                disabled={reviewMutation.isPending}
                                onClick={() => reviewMutation.mutate({ fieldId: field.id, decision: "REJECTED" })}
                                className="btn-secondary"
                              >
                                <X size={14} /> Reject
                              </button>
                            </div>
                          )}
                        </div>
                        {field.review_status === "PENDING" && (
                          <label className="mt-3 block text-xs font-medium text-slate-500">
                            Corrected value
                            <input
                              value={corrections[field.id] ?? ""}
                              onChange={(event) =>
                                setCorrections((current) => ({ ...current, [field.id]: event.target.value }))
                              }
                              className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm font-normal text-slate-700"
                              placeholder="Enter verified value, then choose Correct"
                            />
                          </label>
                        )}
                      </div>
                    ))}
                  </div>
                )}
                {extractionQuery.data.status === "VERIFIED" && extractionQuery.data.fields.length > 0 && (
                  <div className="mt-5 flex flex-col gap-3 rounded-xl border border-emerald-200 bg-emerald-50 p-4 sm:flex-row sm:items-center sm:justify-between">
                    <div>
                      <p className="text-sm font-semibold text-emerald-900">Ready for a supplier invoice draft</p>
                      <p className="mt-1 text-xs text-emerald-800">
                        Requires accepted/corrected invoice number, date, total, and a selected CRM supplier. This
                        creates a draft only.
                      </p>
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
                      {createInvoiceDraftMutation.isPending ? "Creating draft…" : "Create supplier invoice draft"}
                    </button>
                  </div>
                )}
              </>
            )
          )}
        </section>
      )}

      <aside className="rounded-xl border border-blue-200 bg-blue-50 p-4 text-sm text-blue-900">
        <strong>Document intelligence is review-first.</strong> OCR suggestions require human verification. A verified
        supplier invoice can create a Purchases draft; no payment, accounting entry, or stock movement is posted.
      </aside>
    </div>
  );
}
