import { useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight, RefreshCw, ShieldCheck } from "lucide-react";
import { erpApi } from "../../lib/erpApi";
import { apiErrorMessage } from "../../lib/errors";
import { formatDateTime } from "../../lib/format";
import { queryKeys } from "../../lib/queryKeys";

interface AuditEvent {
  id: number;
  event_id: string;
  service: string;
  actor_id: number | null;
  actor_email: string;
  action: string;
  resource: string;
  method: string;
  path: string;
  status_code: number;
  request_id: string;
  ip_address: string | null;
  created_at: string;
}

interface AuditPage {
  count: number;
  offset: number;
  has_more: boolean;
  results: AuditEvent[];
}

const PAGE_SIZE = 50;
const SERVICES = ["auth", "catalog", "crm", "inventory", "sales", "purchases", "documents", "legacy-monolith"];
const METHODS = ["POST", "PUT", "PATCH", "DELETE"];

const methodStyle: Record<string, string> = {
  POST: "bg-emerald-50 text-emerald-700",
  PUT: "bg-sky-50 text-sky-700",
  PATCH: "bg-sky-50 text-sky-700",
  DELETE: "bg-rose-50 text-rose-700",
};

function statusStyle(code: number) {
  if (code >= 500) return "text-rose-700";
  if (code >= 400) return "text-amber-700";
  return "text-emerald-700";
}

export default function AuditPage() {
  const [filters, setFilters] = useState({ service: "", method: "", action: "", date_from: "", date_to: "" });
  const [offset, setOffset] = useState(0);

  const params = {
    ...Object.fromEntries(Object.entries(filters).filter(([, value]) => value !== "")),
    limit: PAGE_SIZE,
    offset,
  };
  const query = useQuery({
    queryKey: queryKeys.audit.events(params),
    queryFn: () => erpApi.audit.events<AuditPage>(params),
    placeholderData: keepPreviousData,
  });

  function updateFilter(name: keyof typeof filters, value: string) {
    setFilters((current) => ({ ...current, [name]: value }));
    setOffset(0);
  }

  const events = query.data?.results ?? [];

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
        <div>
          <p className="text-sm font-medium text-slate-500">Security</p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-slate-950">Audit trail</h1>
          <p className="mt-1 text-sm text-slate-500">
            Every create, update and delete made by your company's users, across all services.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void query.refetch()}
          disabled={query.isFetching}
          className="btn-secondary disabled:cursor-wait disabled:opacity-60"
        >
          <RefreshCw size={16} className={query.isFetching ? "animate-spin" : ""} /> Refresh
        </button>
      </div>

      <section className="card grid gap-3 p-4 sm:grid-cols-2 lg:grid-cols-5">
        <label className="text-xs font-medium text-slate-600">
          Service
          <select
            value={filters.service}
            onChange={(e) => updateFilter("service", e.target.value)}
            className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
          >
            <option value="">All services</option>
            {SERVICES.map((service) => (
              <option key={service} value={service}>
                {service}
              </option>
            ))}
          </select>
        </label>
        <label className="text-xs font-medium text-slate-600">
          Operation
          <select
            value={filters.method}
            onChange={(e) => updateFilter("method", e.target.value)}
            className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
          >
            <option value="">All operations</option>
            {METHODS.map((method) => (
              <option key={method}>{method}</option>
            ))}
          </select>
        </label>
        <label className="text-xs font-medium text-slate-600">
          Action contains
          <input
            value={filters.action}
            onChange={(e) => updateFilter("action", e.target.value)}
            placeholder="e.g. invoices"
            maxLength={120}
            className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
          />
        </label>
        <label className="text-xs font-medium text-slate-600">
          From
          <input
            type="date"
            value={filters.date_from}
            onChange={(e) => updateFilter("date_from", e.target.value)}
            className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
          />
        </label>
        <label className="text-xs font-medium text-slate-600">
          To
          <input
            type="date"
            value={filters.date_to}
            min={filters.date_from || undefined}
            onChange={(e) => updateFilter("date_to", e.target.value)}
            className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
          />
        </label>
      </section>

      {query.isError && (
        <p role="alert" className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
          {apiErrorMessage(query.error)}
        </p>
      )}

      <section className="card overflow-hidden">
        {query.isLoading ? (
          <div className="p-10 text-center text-sm text-slate-500">Loading audit events…</div>
        ) : events.length === 0 ? (
          <div className="flex flex-col items-center p-12 text-center">
            <div className="rounded-2xl bg-brand-50 p-4 text-brand-600">
              <ShieldCheck size={27} />
            </div>
            <h2 className="mt-4 font-semibold text-slate-900">No audit events</h2>
            <p className="mt-1 text-sm text-slate-500">Nothing matches these filters yet.</p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[900px] text-start text-sm">
              <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-5 py-3 text-start">When</th>
                  <th className="px-5 py-3 text-start">User</th>
                  <th className="px-5 py-3 text-start">Service</th>
                  <th className="px-5 py-3 text-start">Operation</th>
                  <th className="px-5 py-3 text-start">Path</th>
                  <th className="px-5 py-3 text-end">Result</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {events.map((event) => (
                  <tr key={event.id} className="align-top">
                    <td className="whitespace-nowrap px-5 py-3 text-slate-600">{formatDateTime(event.created_at)}</td>
                    <td className="px-5 py-3">
                      <p className="font-medium text-slate-800">
                        {event.actor_email || `User #${event.actor_id ?? "?"}`}
                      </p>
                      {event.ip_address && <p className="text-xs text-slate-400">{event.ip_address}</p>}
                    </td>
                    <td className="px-5 py-3">
                      <span className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-600">
                        {event.service}
                      </span>
                    </td>
                    <td className="px-5 py-3">
                      <span
                        className={`rounded-md px-2 py-0.5 text-xs font-semibold ${methodStyle[event.method] ?? "bg-slate-100 text-slate-600"}`}
                      >
                        {event.method}
                      </span>
                    </td>
                    <td className="px-5 py-3">
                      <p className="break-all font-mono text-xs text-slate-700">{event.path}</p>
                      {event.request_id && (
                        <p
                          className="mt-0.5 font-mono text-[11px] text-slate-400"
                          title="Request id (also in gateway logs)"
                        >
                          {event.request_id}
                        </p>
                      )}
                    </td>
                    <td className={`px-5 py-3 text-end font-semibold tabular-nums ${statusStyle(event.status_code)}`}>
                      {event.status_code}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <div className="flex items-center justify-between border-t border-slate-100 px-5 py-3 text-sm text-slate-500">
          <span>{events.length > 0 ? `Showing ${offset + 1}–${offset + events.length}` : "No results"}</span>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
              disabled={offset === 0 || query.isFetching}
              className="btn-secondary px-3 py-1.5 disabled:opacity-50"
              aria-label="Previous page"
            >
              <ChevronLeft size={16} className="rtl:rotate-180" />
            </button>
            <button
              type="button"
              onClick={() => setOffset(offset + PAGE_SIZE)}
              disabled={!query.data?.has_more || query.isFetching}
              className="btn-secondary px-3 py-1.5 disabled:opacity-50"
              aria-label="Next page"
            >
              <ChevronRight size={16} className="rtl:rotate-180" />
            </button>
          </div>
        </div>
      </section>
    </div>
  );
}
