import { useState } from "react";
import type { FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { UserPlus, X } from "lucide-react";
import { useAuth } from "../auth/AuthContext";
import { erpApi } from "../../lib/erpApi";
import { apiErrorMessage } from "../../lib/errors";
import { useLanguage } from "../../lib/i18n";
import type { MessageKey } from "../../lib/i18n";
import { queryKeys } from "../../lib/queryKeys";

const ROLES = ["ADMIN", "MANAGER", "EMPLOYEE"] as const;
type Role = (typeof ROLES)[number];

interface CompanyUser {
  id: number;
  email: string;
  full_name: string;
  is_active: boolean;
  roles: string[];
}

const emptyForm = { full_name: "", email: "", password: "", role: "EMPLOYEE" as Role };

export default function UsersPage() {
  const { t } = useLanguage();
  const { user: me } = useAuth();
  const client = useQueryClient();
  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState(emptyForm);
  const [formError, setFormError] = useState("");
  const [notice, setNotice] = useState("");
  const [rowError, setRowError] = useState("");
  const roleLabel = (role: string) => t(`role.${role}` as MessageKey);

  const usersQuery = useQuery({
    queryKey: queryKeys.auth.users,
    queryFn: () => erpApi.auth.users.list<{ users: CompanyUser[] }>(),
  });
  const users = usersQuery.data?.users ?? [];

  const createMutation = useMutation({
    mutationFn: () => erpApi.auth.users.create(form),
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: queryKeys.auth.users });
      setNotice(t("users.created", { name: form.full_name }));
      setForm(emptyForm);
      setShowForm(false);
    },
    onError: (error) => setFormError(apiErrorMessage(error)),
  });

  const updateMutation = useMutation({
    mutationFn: ({ target, body }: { target: CompanyUser; body: { role?: Role; is_active?: boolean } }) =>
      erpApi.auth.users.update(target.id, body),
    onSuccess: async (_data, { target }) => {
      await client.invalidateQueries({ queryKey: queryKeys.auth.users });
      setRowError("");
      setNotice(t("users.updated", { name: target.full_name }));
    },
    onError: (error) => setRowError(apiErrorMessage(error)),
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFormError("");
    setNotice("");
    createMutation.mutate();
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
        <div>
          <p className="text-sm font-medium text-slate-500">{t("users.kicker")}</p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-slate-950">{t("users.title")}</h1>
          <p className="mt-1 text-sm text-slate-500">{t("users.subtitle")}</p>
        </div>
        <button
          type="button"
          className="btn-primary"
          onClick={() => {
            setShowForm(true);
            setFormError("");
          }}
        >
          <UserPlus size={16} /> {t("users.add")}
        </button>
      </div>

      {notice && (
        <p role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-700">
          {notice}
        </p>
      )}
      {(usersQuery.error || rowError) && (
        <p role="alert" className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
          {rowError || apiErrorMessage(usersQuery.error)}
        </p>
      )}

      <section className="grid gap-3 sm:grid-cols-3">
        {ROLES.map((role) => (
          <article key={role} className="card p-4">
            <p className="font-semibold text-slate-900">{roleLabel(role)}</p>
            <p className="mt-1 text-xs text-slate-500">{t(`users.roleHelp.${role}` as MessageKey)}</p>
          </article>
        ))}
      </section>

      <section className="card overflow-hidden">
        {usersQuery.isLoading ? (
          <div className="p-10 text-center text-sm text-slate-500">{t("users.loading")}</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] text-start text-sm">
              <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-5 py-3 text-start">{t("users.name")}</th>
                  <th className="px-5 py-3 text-start">{t("users.email")}</th>
                  <th className="px-5 py-3 text-start">{t("users.role")}</th>
                  <th className="px-5 py-3 text-start">{t("users.state")}</th>
                  <th className="px-5 py-3 text-end">{t("common.actions")}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {users.map((person) => {
                  const isMe = person.id === me?.id;
                  const role = (person.roles[0] ?? "EMPLOYEE") as Role;
                  return (
                    <tr key={person.id} className={person.is_active ? "" : "text-slate-400"}>
                      <td className="px-5 py-4 font-medium text-slate-800">
                        {person.full_name}
                        {isMe && <span className="ms-2 text-xs font-normal text-slate-400">({t("users.you")})</span>}
                      </td>
                      <td className="px-5 py-4 text-slate-600">{person.email}</td>
                      <td className="px-5 py-4">
                        <select
                          aria-label={`${t("users.role")} – ${person.full_name}`}
                          value={role}
                          disabled={isMe || updateMutation.isPending}
                          onChange={(event) =>
                            updateMutation.mutate({ target: person, body: { role: event.target.value as Role } })
                          }
                          className="rounded-lg border border-slate-200 px-2 py-1.5 text-sm disabled:bg-slate-50"
                        >
                          {ROLES.map((option) => (
                            <option key={option} value={option}>
                              {roleLabel(option)}
                            </option>
                          ))}
                        </select>
                      </td>
                      <td className="px-5 py-4">
                        <span
                          className={`rounded-full px-2.5 py-1 text-xs font-semibold ${person.is_active ? "bg-emerald-50 text-emerald-700" : "bg-slate-100 text-slate-500"}`}
                        >
                          {person.is_active ? t("users.active") : t("users.inactive")}
                        </span>
                      </td>
                      <td className="px-5 py-4 text-end">
                        {!isMe && (
                          <button
                            type="button"
                            disabled={updateMutation.isPending}
                            onClick={() =>
                              updateMutation.mutate({ target: person, body: { is_active: !person.is_active } })
                            }
                            className={`rounded-lg px-2.5 py-1.5 text-xs font-semibold ${person.is_active ? "text-rose-600 hover:bg-rose-50" : "text-brand-600 hover:bg-brand-50"}`}
                          >
                            {person.is_active ? t("users.deactivate") : t("users.activate")}
                          </button>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {showForm && (
        <div className="fixed inset-0 z-40 flex items-center justify-center bg-slate-950/40 p-4">
          <section
            role="dialog"
            aria-modal="true"
            aria-labelledby="new-user-title"
            className="w-full max-w-md rounded-2xl bg-white p-6 shadow-2xl"
          >
            <div className="flex items-start justify-between">
              <h2 id="new-user-title" className="text-lg font-semibold text-slate-950">
                {t("users.add")}
              </h2>
              <button
                type="button"
                onClick={() => setShowForm(false)}
                aria-label={t("common.close")}
                className="rounded-lg p-2 text-slate-400 hover:bg-slate-100"
              >
                <X size={18} />
              </button>
            </div>
            <form onSubmit={submit} className="mt-5 space-y-4">
              <label className="block text-sm font-medium text-slate-700">
                {t("users.name")}
                <input
                  required
                  maxLength={150}
                  value={form.full_name}
                  onChange={(event) => setForm({ ...form, full_name: event.target.value })}
                  className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5"
                />
              </label>
              <label className="block text-sm font-medium text-slate-700">
                {t("users.email")}
                <input
                  required
                  type="email"
                  value={form.email}
                  onChange={(event) => setForm({ ...form, email: event.target.value })}
                  className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5"
                />
              </label>
              <label className="block text-sm font-medium text-slate-700">
                {t("users.password")}
                <input
                  required
                  type="password"
                  minLength={8}
                  autoComplete="new-password"
                  value={form.password}
                  onChange={(event) => setForm({ ...form, password: event.target.value })}
                  className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5"
                />
                <span className="mt-1 block text-xs font-normal text-slate-400">{t("users.passwordHint")}</span>
              </label>
              <label className="block text-sm font-medium text-slate-700">
                {t("users.role")}
                <select
                  value={form.role}
                  onChange={(event) => setForm({ ...form, role: event.target.value as Role })}
                  className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5"
                >
                  {ROLES.map((role) => (
                    <option key={role} value={role}>
                      {roleLabel(role)}
                    </option>
                  ))}
                </select>
                <span className="mt-1 block text-xs font-normal text-slate-400">
                  {t(`users.roleHelp.${form.role}` as MessageKey)}
                </span>
              </label>
              {formError && (
                <p role="alert" className="rounded-lg bg-rose-50 p-3 text-sm text-rose-700">
                  {formError}
                </p>
              )}
              <div className="flex justify-end gap-3 border-t border-slate-100 pt-4">
                <button type="button" onClick={() => setShowForm(false)} className="btn-secondary">
                  {t("common.cancel")}
                </button>
                <button type="submit" disabled={createMutation.isPending} className="btn-primary">
                  {createMutation.isPending ? t("users.creating") : t("users.create")}
                </button>
              </div>
            </form>
          </section>
        </div>
      )}
    </div>
  );
}
