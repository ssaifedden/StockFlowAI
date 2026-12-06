import { useState } from "react";
import type { FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Archive, Edit3, MapPin, Plus, Warehouse as WarehouseIcon, X } from "lucide-react";
import { erpApi } from "../../lib/erpApi";
import { queryKeys } from "../../lib/queryKeys";
import { apiErrorMessage as errorMessage } from "../../lib/errors";
import { useConfirm } from "../../components/ConfirmDialog";
import { useLanguage } from "../../lib/i18n";

interface WarehouseRecord {
  id: number;
  name: string;
  address: string;
  is_default: boolean;
  is_active: boolean;
  created_at: string;
}
type WarehouseForm = { name: string; address: string; is_default: boolean };
const emptyForm: WarehouseForm = { name: "", address: "", is_default: false };

export default function WarehousesPage() {
  const client = useQueryClient();
  const { t } = useLanguage();
  const confirm = useConfirm();
  const [isOpen, setIsOpen] = useState(false);
  const [editing, setEditing] = useState<WarehouseRecord | null>(null);
  const [form, setForm] = useState<WarehouseForm>(emptyForm);
  const [formError, setFormError] = useState("");
  const query = useQuery({
    queryKey: queryKeys.inventory.warehouses(),
    queryFn: () => erpApi.inventory.warehouses.list<WarehouseRecord[]>(),
  });

  const saveMutation = useMutation({
    mutationFn: () =>
      editing
        ? erpApi.inventory.warehouses.update<WarehouseRecord, WarehouseForm>(editing.id, form)
        : erpApi.inventory.warehouses.create<WarehouseRecord, WarehouseForm>(form),
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: queryKeys.inventory.all });
      setIsOpen(false);
      setEditing(null);
      setForm(emptyForm);
      setFormError("");
    },
    onError: (error) => setFormError(errorMessage(error)),
  });
  const archiveMutation = useMutation({
    mutationFn: (id: number) => erpApi.inventory.warehouses.deactivate(id),
    onSuccess: () => client.invalidateQueries({ queryKey: queryKeys.inventory.all }),
  });
  const warehouses = query.data ?? [];

  function openCreate() {
    setEditing(null);
    setForm(emptyForm);
    setFormError("");
    setIsOpen(true);
  }
  function openEdit(item: WarehouseRecord) {
    setEditing(item);
    setForm({ name: item.name, address: item.address ?? "", is_default: item.is_default });
    setFormError("");
    setIsOpen(true);
  }
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFormError("");
    if (!form.name.trim()) {
      setFormError(t("warehouses.error.nameRequired"));
      return;
    }
    saveMutation.mutate();
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <p className="text-sm font-medium text-slate-500">{t("warehouses.kicker")}</p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-slate-950">{t("warehouses.title")}</h1>
          <p className="mt-1 text-sm text-slate-500">{t("warehouses.subtitle")}</p>
        </div>
        <button type="button" onClick={openCreate} className="btn-primary">
          <Plus size={17} /> {t("warehouses.add")}
        </button>
      </div>
      <section className="grid gap-4 sm:grid-cols-3">
        <article className="card p-5">
          <p className="text-sm font-medium text-slate-500">{t("warehouses.activeCount")}</p>
          <p className="mt-3 text-2xl font-semibold text-slate-950">{query.isLoading ? "—" : warehouses.length}</p>
        </article>
        <article className="card p-5">
          <p className="text-sm font-medium text-slate-500">{t("warehouses.defaultLocation")}</p>
          <p className="mt-3 truncate text-lg font-semibold text-slate-950">
            {warehouses.find((item) => item.is_default)?.name ?? t("warehouses.notSet")}
          </p>
        </article>
        <article className="card p-5">
          <p className="text-sm font-medium text-slate-500">{t("warehouses.statusTitle")}</p>
          <p className="mt-3 text-lg font-semibold text-emerald-600">
            {query.isLoading
              ? "—"
              : query.isError
                ? t("warehouses.status.unavailable")
                : warehouses.length
                  ? t("warehouses.status.operational")
                  : t("warehouses.status.setupRequired")}
          </p>
        </article>
      </section>
      {query.error && (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700"
        >
          <span>{errorMessage(query.error)}</span>
          <button
            type="button"
            onClick={() => void query.refetch()}
            className="font-semibold underline underline-offset-2"
          >
            {t("warehouses.retry")}
          </button>
        </div>
      )}
      {archiveMutation.error && (
        <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
          {errorMessage(archiveMutation.error)}
        </div>
      )}
      {query.isLoading ? (
        <div className="card p-10 text-center text-sm text-slate-500">{t("warehouses.loading")}</div>
      ) : query.isError ? (
        <div className="card p-10 text-center text-sm text-slate-500">{t("warehouses.unavailableHint")}</div>
      ) : warehouses.length === 0 ? (
        <div className="card flex flex-col items-center p-12 text-center">
          <div className="rounded-2xl bg-brand-50 p-4 text-brand-600">
            <WarehouseIcon size={28} />
          </div>
          <h2 className="mt-4 font-semibold text-slate-900">{t("warehouses.emptyTitle")}</h2>
          <p className="mt-1 max-w-sm text-sm text-slate-500">{t("warehouses.emptyHint")}</p>
          <button onClick={openCreate} className="btn-primary mt-5">
            <Plus size={16} /> {t("warehouses.create")}
          </button>
        </div>
      ) : (
        <section className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {warehouses.map((item) => (
            <article key={item.id} className="card p-5">
              <div className="flex items-start justify-between gap-3">
                <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-brand-50 text-brand-600">
                  <WarehouseIcon size={21} />
                </div>
                <div className="flex gap-1">
                  <button
                    type="button"
                    onClick={() => openEdit(item)}
                    aria-label={t("warehouses.editLabel", { name: item.name })}
                    className="rounded-lg p-2 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
                  >
                    <Edit3 size={16} />
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      void confirm({ message: t("warehouses.archiveConfirm", { name: item.name }), danger: true }).then(
                        (confirmed) => {
                          if (confirmed) archiveMutation.mutate(item.id);
                        },
                      );
                    }}
                    disabled={archiveMutation.isPending}
                    aria-label={t("warehouses.archiveLabel", { name: item.name })}
                    className="rounded-lg p-2 text-slate-400 hover:bg-rose-50 hover:text-rose-600 disabled:opacity-50"
                  >
                    <Archive size={16} />
                  </button>
                </div>
              </div>
              <div className="mt-4 flex items-center gap-2">
                <h2 className="font-semibold text-slate-900">{item.name}</h2>
                {item.is_default && (
                  <span className="rounded-full bg-brand-50 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide text-brand-700">
                    {t("warehouses.default")}
                  </span>
                )}
              </div>
              <p className="mt-2 flex min-h-10 items-start gap-2 text-sm leading-5 text-slate-500">
                <MapPin size={15} className="mt-0.5 shrink-0" />
                {item.address || t("warehouses.noAddress")}
              </p>
              <div className="mt-5 border-t border-slate-100 pt-4">
                <span className="inline-flex items-center gap-2 text-xs font-semibold text-emerald-700">
                  <span className="h-2 w-2 rounded-full bg-emerald-500" />
                  {t("warehouses.active")}
                </span>
              </div>
            </article>
          ))}
        </section>
      )}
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
            aria-labelledby="warehouse-title"
            className="w-full max-w-lg rounded-2xl bg-white p-6 shadow-2xl"
          >
            <div className="flex items-start justify-between">
              <div>
                <h2 id="warehouse-title" className="text-lg font-semibold text-slate-950">
                  {editing ? t("warehouses.editTitle") : t("warehouses.create")}
                </h2>
                <p className="mt-1 text-sm text-slate-500">{t("warehouses.dialogSubtitle")}</p>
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
                {t("warehouses.field.name")}
                <input
                  required
                  maxLength={150}
                  value={form.name}
                  onChange={(e) => setForm({ ...form, name: e.target.value })}
                  placeholder={t("warehouses.field.namePlaceholder")}
                  className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5 outline-none focus:border-brand-500 focus:ring-4 focus:ring-brand-100"
                />
              </label>
              <label className="block text-sm font-medium text-slate-700">
                {t("warehouses.field.address")}{" "}
                <span className="font-normal text-slate-400">{t("common.optional")}</span>
                <textarea
                  rows={3}
                  value={form.address}
                  onChange={(e) => setForm({ ...form, address: e.target.value })}
                  className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5 outline-none focus:border-brand-500 focus:ring-4 focus:ring-brand-100"
                />
              </label>
              <label className="flex items-center gap-2 text-sm text-slate-700">
                <input
                  type="checkbox"
                  checked={form.is_default}
                  onChange={(e) => setForm({ ...form, is_default: e.target.checked })}
                  className="h-4 w-4 rounded border-slate-300 text-brand-600"
                />
                {t("warehouses.field.isDefault")}
              </label>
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
                  {saveMutation.isPending
                    ? t("common.saving")
                    : editing
                      ? t("warehouses.saveChanges")
                      : t("warehouses.create")}
                </button>
              </div>
            </form>
          </section>
        </div>
      )}
    </div>
  );
}
