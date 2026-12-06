import { useState } from "react";
import type { FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Archive, Edit3, Mail, MapPin, Phone, Plus, Search, Truck, Users, X } from "lucide-react";
import { erpApi } from "../../lib/erpApi";
import { queryKeys } from "../../lib/queryKeys";
import { apiErrorMessage as errorMessage } from "../../lib/errors";
import { formatMoney, formatNumber } from "../../lib/format";
import { useConfirm } from "../../components/ConfirmDialog";
import StatusBadge from "../../components/StatusBadge";
import { useLanguage } from "../../lib/i18n";
import type { MessageKey, TranslateVars } from "../../lib/i18n";

interface Contact {
  id: number;
  name: string;
  email: string;
  phone: string;
  address: string;
  ice: string;
  is_active: boolean;
  created_at: string;
  updated_at: string;
  credit_limit?: string;
  lead_time_days?: number;
}
interface ApiPage<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}
type ContactKind = "customers" | "suppliers";
type ContactForm = {
  name: string;
  email: string;
  phone: string;
  address: string;
  ice: string;
  credit_limit: string;
  lead_time_days: string;
};
const emptyForm: ContactForm = {
  name: "",
  email: "",
  phone: "",
  address: "",
  ice: "",
  credit_limit: "0.00",
  lead_time_days: "0",
};

export default function ContactsPage({ kind }: { kind: ContactKind }) {
  const { t } = useLanguage();
  const confirm = useConfirm();
  const isCustomer = kind === "customers";
  /** Text that differs between the customers and suppliers variants of this page. */
  const tk = (suffix: string, vars?: TranslateVars) => t(`contacts.${kind}.${suffix}` as MessageKey, vars);
  const Icon = isCustomer ? Users : Truck;
  const client = useQueryClient();
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [isOpen, setIsOpen] = useState(false);
  const [editing, setEditing] = useState<Contact | null>(null);
  const [form, setForm] = useState<ContactForm>(emptyForm);
  const [formError, setFormError] = useState("");

  const query = useQuery({
    queryKey: isCustomer ? queryKeys.crm.customers({ search, page }) : queryKeys.crm.suppliers({ search, page }),
    queryFn: () =>
      isCustomer
        ? erpApi.crm.customers.list<ApiPage<Contact>>({ search: search.trim() || undefined, page, page_size: 10 })
        : erpApi.crm.suppliers.list<ApiPage<Contact>>({ search: search.trim() || undefined, page, page_size: 10 }),
  });

  const saveMutation = useMutation({
    mutationFn: () => {
      const common = {
        name: form.name.trim(),
        email: form.email.trim(),
        phone: form.phone.trim(),
        address: form.address.trim(),
        ice: form.ice.trim(),
      };
      return isCustomer
        ? editing
          ? erpApi.crm.customers.update<Contact, typeof common & { credit_limit: string }>(editing.id, {
              ...common,
              credit_limit: form.credit_limit,
            })
          : erpApi.crm.customers.create<Contact, typeof common & { credit_limit: string }>({
              ...common,
              credit_limit: form.credit_limit,
            })
        : editing
          ? erpApi.crm.suppliers.update<Contact, typeof common & { lead_time_days: number }>(editing.id, {
              ...common,
              lead_time_days: Number(form.lead_time_days),
            })
          : erpApi.crm.suppliers.create<Contact, typeof common & { lead_time_days: number }>({
              ...common,
              lead_time_days: Number(form.lead_time_days),
            });
    },
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: queryKeys.crm.all });
      setIsOpen(false);
      setEditing(null);
      setForm(emptyForm);
      setFormError("");
    },
    onError: (error) => setFormError(errorMessage(error)),
  });

  const archiveMutation = useMutation({
    mutationFn: (id: number) =>
      isCustomer ? erpApi.crm.customers.deactivate(id) : erpApi.crm.suppliers.deactivate(id),
    onSuccess: () => client.invalidateQueries({ queryKey: queryKeys.crm.all }),
  });

  const rows = query.data?.results ?? [];
  const count = query.data?.count ?? 0;
  const pageCount = Math.max(1, Math.ceil(count / 10));

  function openCreate() {
    setEditing(null);
    setForm(emptyForm);
    setFormError("");
    setIsOpen(true);
  }
  function openEdit(item: Contact) {
    setEditing(item);
    setForm({
      name: item.name,
      email: item.email ?? "",
      phone: item.phone ?? "",
      address: item.address ?? "",
      ice: item.ice ?? "",
      credit_limit: item.credit_limit ?? "0.00",
      lead_time_days: String(item.lead_time_days ?? 0),
    });
    setFormError("");
    setIsOpen(true);
  }
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFormError("");
    if (!form.name.trim()) {
      setFormError(t("contacts.error.nameRequired"));
      return;
    }
    if (isCustomer && (!Number.isFinite(Number(form.credit_limit)) || Number(form.credit_limit) < 0)) {
      setFormError(t("contacts.error.creditNegative"));
      return;
    }
    if (!isCustomer && (!Number.isInteger(Number(form.lead_time_days)) || Number(form.lead_time_days) < 0)) {
      setFormError(t("contacts.error.leadTimeInvalid"));
      return;
    }
    saveMutation.mutate();
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <p className="text-sm font-medium text-slate-500">{t("contacts.eyebrow")}</p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-slate-950">{tk("title")}</h1>
          <p className="mt-1 text-sm text-slate-500">{tk("subtitle")}</p>
        </div>
        <button onClick={openCreate} className="btn-primary">
          <Plus size={17} /> {tk("add")}
        </button>
      </div>
      <section className="grid gap-4 sm:grid-cols-3">
        <article className="card p-5">
          <p className="text-sm font-medium text-slate-500">{tk("activeLabel")}</p>
          <p className="mt-3 text-2xl font-semibold text-slate-950">{query.isLoading ? "—" : formatNumber(count)}</p>
        </article>
        <article className="card p-5">
          <p className="text-sm font-medium text-slate-500">{t("contacts.currentPage")}</p>
          <p className="mt-3 text-2xl font-semibold text-slate-950">
            {query.isLoading ? "—" : t("contacts.pageOf", { page, pages: pageCount })}
          </p>
        </article>
        <article className="card p-5">
          <p className="text-sm font-medium text-slate-500">{t("contacts.directoryStatus")}</p>
          <p className="mt-3 text-lg font-semibold text-emerald-600">{t("contacts.connected")}</p>
        </article>
      </section>
      <section className="card overflow-hidden">
        <div className="flex flex-col gap-3 border-b border-slate-100 p-5 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="font-semibold text-slate-900">{tk("directory")}</h2>
            <p className="mt-1 text-sm text-slate-500">{t("contacts.searchHint")}</p>
          </div>
          <label className="flex items-center gap-2 rounded-xl border border-slate-200 px-3 py-2.5 sm:w-80">
            <Search size={16} className="text-slate-400" />
            <input
              aria-label={tk("searchAria")}
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
              placeholder={t("contacts.searchPlaceholder")}
              className="w-full text-sm outline-none"
            />
          </label>
        </div>
        {query.isLoading ? (
          <div className="p-10 text-center text-sm text-slate-500">{tk("loading")}</div>
        ) : query.isError ? (
          <div role="alert" className="p-8 text-center text-sm text-rose-700">
            {errorMessage(query.error)}
            <div>
              <button onClick={() => void query.refetch()} className="btn-secondary mt-3">
                {t("contacts.tryAgain")}
              </button>
            </div>
          </div>
        ) : rows.length === 0 ? (
          <div className="flex flex-col items-center p-12 text-center">
            <div className="rounded-2xl bg-brand-50 p-4 text-brand-600">
              <Icon size={27} />
            </div>
            <h2 className="mt-4 font-semibold text-slate-900">
              {search ? t("contacts.noMatchTitle") : tk("emptyTitle")}
            </h2>
            <p className="mt-1 text-sm text-slate-500">{search ? t("contacts.noMatchHint") : tk("emptyHint")}</p>
            {!search && (
              <button onClick={openCreate} className="btn-primary mt-5">
                <Plus size={16} /> {tk("add")}
              </button>
            )}
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[760px] text-start text-sm">
              <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-5 py-3">{t("contacts.col.name")}</th>
                  <th className="px-5 py-3">{t("contacts.col.contact")}</th>
                  <th className="px-5 py-3">{t("contacts.col.ice")}</th>
                  <th className="px-5 py-3">
                    {isCustomer ? t("contacts.col.creditLimit") : t("contacts.col.leadTime")}
                  </th>
                  <th className="px-5 py-3">{t("contacts.col.status")}</th>
                  <th className="px-5 py-3 text-end">{t("common.actions")}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {rows.map((item) => (
                  <tr key={item.id} className="hover:bg-slate-50/70">
                    <td className="px-5 py-4">
                      <p className="font-semibold text-slate-800">{item.name}</p>
                      <p className="mt-1 flex items-center gap-1 text-xs text-slate-400">
                        <MapPin size={12} />
                        {item.address || t("contacts.noAddress")}
                      </p>
                    </td>
                    <td className="px-5 py-4">
                      <p className="flex items-center gap-2 text-slate-600">
                        {item.email ? (
                          <>
                            <Mail size={13} className="text-slate-400" />
                            {item.email}
                          </>
                        ) : (
                          "—"
                        )}
                      </p>
                      <p className="mt-1 flex items-center gap-2 text-xs text-slate-400">
                        {item.phone ? (
                          <>
                            <Phone size={12} />
                            {item.phone}
                          </>
                        ) : (
                          ""
                        )}
                      </p>
                    </td>
                    <td className="px-5 py-4 text-slate-500">{item.ice || "—"}</td>
                    <td className="px-5 py-4 font-medium text-slate-700">
                      {isCustomer
                        ? formatMoney(item.credit_limit)
                        : t("contacts.leadDays", { count: formatNumber(item.lead_time_days ?? 0) })}
                    </td>
                    <td className="px-5 py-4">
                      <StatusBadge tone="success">{t("contacts.active")}</StatusBadge>
                    </td>
                    <td className="px-5 py-4">
                      <div className="flex justify-end gap-1">
                        <button
                          onClick={() => openEdit(item)}
                          aria-label={t("contacts.editAria", { name: item.name })}
                          className="rounded-lg p-2 text-slate-500 hover:bg-brand-50 hover:text-brand-700"
                        >
                          <Edit3 size={16} />
                        </button>
                        <button
                          onClick={() => {
                            void confirm({ message: tk("archiveConfirm", { name: item.name }), danger: true }).then(
                              (confirmed) => {
                                if (confirmed) archiveMutation.mutate(item.id);
                              },
                            );
                          }}
                          disabled={archiveMutation.isPending}
                          aria-label={t("contacts.archiveAria", { name: item.name })}
                          className="rounded-lg p-2 text-slate-500 hover:bg-rose-50 hover:text-rose-600 disabled:opacity-50"
                        >
                          <Archive size={16} />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {archiveMutation.isError && (
          <p role="alert" className="border-t border-rose-100 bg-rose-50 px-5 py-3 text-sm text-rose-700">
            {errorMessage(archiveMutation.error)}
          </p>
        )}
        <div className="flex items-center justify-between border-t border-slate-100 px-5 py-3">
          <p className="text-xs text-slate-400">{tk("count", { count: formatNumber(count) })}</p>
          <div className="flex items-center gap-2">
            <button
              disabled={page <= 1 || query.isFetching}
              onClick={() => setPage((current) => current - 1)}
              className="btn-secondary disabled:opacity-40"
            >
              {t("common.previous")}
            </button>
            <span className="text-xs text-slate-500">{t("contacts.pageOf", { page, pages: pageCount })}</span>
            <button
              disabled={page >= pageCount || query.isFetching}
              onClick={() => setPage((current) => current + 1)}
              className="btn-secondary disabled:opacity-40"
            >
              {t("common.next")}
            </button>
          </div>
        </div>
      </section>
      {isOpen && (
        <div
          className="fixed inset-0 z-40 flex items-center justify-center overflow-y-auto bg-slate-950/40 p-4"
          onMouseDown={(e) => {
            if (e.target === e.currentTarget) setIsOpen(false);
          }}
        >
          <section
            role="dialog"
            aria-modal="true"
            aria-labelledby="contact-title"
            className="my-6 w-full max-w-xl rounded-2xl bg-white p-6 shadow-2xl"
          >
            <div className="flex items-start justify-between">
              <div>
                <h2 id="contact-title" className="text-lg font-semibold text-slate-950">
                  {editing ? tk("edit") : tk("create")}
                </h2>
                <p className="mt-1 text-sm text-slate-500">{t("contacts.modal.subtitle")}</p>
              </div>
              <button
                onClick={() => setIsOpen(false)}
                aria-label={t("common.close")}
                className="rounded-lg p-2 text-slate-400 hover:bg-slate-100"
              >
                <X size={18} />
              </button>
            </div>
            <form onSubmit={submit} className="mt-5 space-y-4">
              <label className="block text-sm font-medium text-slate-700">
                {t("contacts.field.name")}
                <input
                  required
                  maxLength={150}
                  value={form.name}
                  onChange={(e) => setForm({ ...form, name: e.target.value })}
                  className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5"
                />
              </label>
              <div className="grid gap-4 sm:grid-cols-2">
                <label className="block text-sm font-medium text-slate-700">
                  {t("contacts.field.email")}
                  <input
                    type="email"
                    value={form.email}
                    onChange={(e) => setForm({ ...form, email: e.target.value })}
                    className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5"
                  />
                </label>
                <label className="block text-sm font-medium text-slate-700">
                  {t("contacts.field.phone")}
                  <input
                    maxLength={30}
                    value={form.phone}
                    onChange={(e) => setForm({ ...form, phone: e.target.value })}
                    className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5"
                  />
                </label>
              </div>
              <label className="block text-sm font-medium text-slate-700">
                {t("contacts.field.address")}
                <textarea
                  rows={2}
                  value={form.address}
                  onChange={(e) => setForm({ ...form, address: e.target.value })}
                  className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5"
                />
              </label>
              <label className="block text-sm font-medium text-slate-700">
                {t("contacts.field.ice")} <span className="font-normal text-slate-400">{t("common.optional")}</span>
                <input
                  maxLength={15}
                  value={form.ice}
                  onChange={(e) => setForm({ ...form, ice: e.target.value })}
                  className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5"
                />
              </label>
              {isCustomer ? (
                <label className="block text-sm font-medium text-slate-700">
                  {t("contacts.field.creditLimit")}
                  <input
                    type="number"
                    min="0"
                    step="0.01"
                    value={form.credit_limit}
                    onChange={(e) => setForm({ ...form, credit_limit: e.target.value })}
                    className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5"
                  />
                </label>
              ) : (
                <label className="block text-sm font-medium text-slate-700">
                  {t("contacts.field.leadTime")}
                  <input
                    type="number"
                    min="0"
                    step="1"
                    value={form.lead_time_days}
                    onChange={(e) => setForm({ ...form, lead_time_days: e.target.value })}
                    className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5"
                  />
                </label>
              )}
              {formError && (
                <p role="alert" className="rounded-lg bg-rose-50 p-3 text-sm text-rose-700">
                  {formError}
                </p>
              )}
              <div className="flex justify-end gap-3 border-t border-slate-100 pt-4">
                <button type="button" onClick={() => setIsOpen(false)} className="btn-secondary">
                  {t("common.cancel")}
                </button>
                <button type="submit" disabled={saveMutation.isPending} className="btn-primary disabled:opacity-60">
                  {saveMutation.isPending ? t("common.saving") : editing ? t("contacts.saveChanges") : tk("create")}
                </button>
              </div>
            </form>
          </section>
        </div>
      )}
    </div>
  );
}
