import { useState } from "react";
import type { FormEvent } from "react";
import { Boxes, Eye, EyeOff, LockKeyhole } from "lucide-react";
import { Navigate } from "react-router-dom";
import { useAuth } from "./AuthContext";
import axios from "axios";
import { apiErrorMessage } from "../../lib/errors";
import { LanguageSwitcher, useLanguage } from "../../lib/i18n";

export default function LoginPage() {
  const { signIn, status } = useAuth();
  const { t } = useLanguage();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  if (status === "authenticated") return <Navigate to="/" replace />;

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      await signIn({ email: email.trim(), password });
    } catch (requestError) {
      if (axios.isAxiosError(requestError) && requestError.response?.status === 429) {
        setError(apiErrorMessage(requestError));
      } else if (axios.isAxiosError(requestError)) {
        const detail = requestError.response?.data?.detail;
        setError(typeof detail === "string" ? detail : t("auth.failed"));
      } else {
        setError(t("error.generic"));
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="relative flex min-h-screen items-center justify-center bg-slate-50 px-4 py-10">
      <div className="absolute end-4 top-4">
        <LanguageSwitcher />
      </div>
      <section className="w-full max-w-md">
        <div className="mb-8 flex items-center justify-center gap-3">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-brand-600 text-white">
            <Boxes size={25} />
          </div>
          <div>
            <p className="text-xl font-bold tracking-tight text-slate-950">
              StockFlow<span className="text-brand-600">AI</span>
            </p>
            <p className="text-[11px] font-semibold tracking-[0.16em] text-slate-400">
              {t("layout.businessWorkspace")}
            </p>
          </div>
        </div>
        <div className="card p-7 sm:p-8">
          <div className="mb-7">
            <div className="mb-4 inline-flex rounded-xl bg-brand-50 p-3 text-brand-600">
              <LockKeyhole size={21} />
            </div>
            <h1 className="text-2xl font-semibold tracking-tight text-slate-950">{t("auth.welcome")}</h1>
            <p className="mt-2 text-sm text-slate-500">{t("auth.subtitle")}</p>
          </div>
          <form onSubmit={handleSubmit} className="space-y-5">
            <div>
              <label htmlFor="email" className="mb-2 block text-sm font-medium text-slate-700">
                {t("auth.email")}
              </label>
              <input
                id="email"
                type="email"
                autoComplete="username"
                required
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                placeholder="you@company.com"
                dir="ltr"
                className="w-full rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none transition focus:border-brand-500 focus:ring-4 focus:ring-brand-100"
              />
            </div>
            <div>
              <label htmlFor="password" className="mb-2 block text-sm font-medium text-slate-700">
                {t("auth.password")}
              </label>
              <div className="relative">
                <input
                  id="password"
                  type={showPassword ? "text" : "password"}
                  autoComplete="current-password"
                  required
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  placeholder={t("auth.passwordPlaceholder")}
                  className="w-full rounded-xl border border-slate-200 bg-white px-4 py-3 pe-12 text-sm outline-none transition focus:border-brand-500 focus:ring-4 focus:ring-brand-100"
                />
                <button
                  type="button"
                  aria-label={showPassword ? t("auth.hidePassword") : t("auth.showPassword")}
                  onClick={() => setShowPassword((value) => !value)}
                  className="absolute inset-y-0 end-3 text-slate-400 hover:text-slate-700"
                >
                  {showPassword ? <EyeOff size={18} /> : <Eye size={18} />}
                </button>
              </div>
            </div>
            {error && (
              <p
                role="alert"
                className="rounded-xl border border-rose-100 bg-rose-50 px-3 py-2.5 text-sm text-rose-700"
              >
                {error}
              </p>
            )}
            <button
              type="submit"
              disabled={submitting}
              className="btn-primary w-full py-3 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {submitting ? t("auth.signingIn") : t("auth.signIn")}
            </button>
          </form>
        </div>
        <p className="mt-6 text-center text-xs text-slate-400">{t("auth.secure")}</p>
      </section>
    </main>
  );
}
