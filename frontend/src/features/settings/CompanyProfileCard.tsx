import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Building2 } from "lucide-react";
import { useAuth } from "../auth/AuthContext";
import { erpApi } from "../../lib/erpApi";
import { apiErrorMessage } from "../../lib/errors";
import { useLanguage } from "../../lib/i18n";
import type { MessageKey } from "../../lib/i18n";
import { queryKeys } from "../../lib/queryKeys";

interface Company {
  id: number;
  name: string;
  email: string | null;
  phone: string | null;
  address: string | null;
  ice: string | null;
  if_number: string;
  rc_number: string;
  tp_number: string;
  bank_details: string;
  payment_terms: string;
}
type EditableField = Exclude<keyof Company, "id">;

const FIELDS: { name: EditableField; label: MessageKey; wide?: boolean; type?: string; pattern?: string }[] = [
  { name: "name", label: "company.name", wide: true },
  { name: "email", label: "company.email", type: "email" },
  { name: "phone", label: "company.phone" },
  { name: "address", label: "company.address", wide: true },
  { name: "ice", label: "company.ice", pattern: "\\d{15}" },
  { name: "if_number", label: "company.if" },
  { name: "rc_number", label: "company.rc" },
  { name: "tp_number", label: "company.tp" },
  { name: "bank_details", label: "company.bank", wide: true },
  { name: "payment_terms", label: "company.terms", wide: true },
];

/** Company identity printed on invoices. Everyone can read it; MANAGE_COMPANY may edit it. */
export default function CompanyProfileCard() {
  const { t } = useLanguage();
  const { can } = useAuth();
  const canEdit = can("MANAGE_COMPANY");
  const client = useQueryClient();
  const [form, setForm] = useState<Partial<Company>>({});
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);

  const companyQuery = useQuery({
    queryKey: queryKeys.auth.company,
    queryFn: () => erpApi.auth.company.get<Company>(),
  });
  useEffect(() => {
    if (companyQuery.data) setForm(companyQuery.data);
  }, [companyQuery.data]);

  const saveMutation = useMutation({
    mutationFn: () => {
      const body = Object.fromEntries(FIELDS.map(({ name }) => [name, (form[name] ?? "").toString().trim()]));
      return erpApi.auth.company.update<Company, typeof body>(body);
    },
    onSuccess: (company) => {
      client.setQueryData(queryKeys.auth.company, company);
      setSaved(true);
      setError("");
    },
    onError: (failure) => setError(apiErrorMessage(failure)),
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaved(false);
    saveMutation.mutate();
  }

  return (
    <section className="card p-5">
      <div className="flex items-start gap-4">
        <span className="rounded-xl bg-brand-50 p-3 text-brand-600">
          <Building2 size={20} />
        </span>
        <div className="min-w-0 flex-1">
          <h2 className="font-semibold text-slate-900">{t("company.title")}</h2>
          <p className="mt-1 text-sm text-slate-500">
            {t("company.subtitle")} {!canEdit && t("company.readOnly")}
          </p>
        </div>
      </div>
      {companyQuery.error ? (
        <p role="alert" className="mt-4 rounded-lg bg-rose-50 p-3 text-sm text-rose-700">
          {apiErrorMessage(companyQuery.error)}
        </p>
      ) : (
        <form onSubmit={submit} className="mt-5 grid gap-4 sm:grid-cols-2">
          {FIELDS.map(({ name, label, wide, type, pattern }) => (
            <label key={name} className={`block text-sm font-medium text-slate-700 ${wide ? "sm:col-span-2" : ""}`}>
              {t(label)}
              <input
                type={type ?? "text"}
                pattern={pattern}
                required={name === "name"}
                readOnly={!canEdit}
                value={(form[name] ?? "").toString()}
                onChange={(event) => {
                  setSaved(false);
                  setForm({ ...form, [name]: event.target.value });
                }}
                className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5 read-only:bg-slate-50 read-only:text-slate-500"
              />
            </label>
          ))}
          {error && (
            <p role="alert" className="rounded-lg bg-rose-50 p-3 text-sm text-rose-700 sm:col-span-2">
              {error}
            </p>
          )}
          {canEdit && (
            <div className="flex items-center justify-end gap-3 sm:col-span-2">
              {saved && (
                <span role="status" className="text-sm text-emerald-700">
                  {t("company.saved")}
                </span>
              )}
              <button type="submit" disabled={saveMutation.isPending || companyQuery.isLoading} className="btn-primary">
                {saveMutation.isPending ? t("common.saving") : t("common.save")}
              </button>
            </div>
          )}
        </form>
      )}
    </section>
  );
}
