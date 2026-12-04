import { useState } from "react";
import type { FormEvent } from "react";
import { Boxes, Eye, EyeOff, LockKeyhole } from "lucide-react";
import { Navigate } from "react-router-dom";
import { useAuth } from "./AuthContext";
import axios from "axios";
import { languageOptions, useI18n } from "../../i18n/I18nProvider";

export default function LoginPage() {
  const { signIn, status } = useAuth();
  const { language, setLanguage, t } = useI18n();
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
      if (axios.isAxiosError(requestError)) {
        const detail = requestError.response?.data?.detail;
        setError(typeof detail === "string" ? detail : "Unable to sign in. Check your details and try again.");
      } else {
        setError("Something went wrong. Please try again.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="relative flex min-h-screen items-center justify-center bg-slate-50 px-4 py-10">
      <label className="absolute right-4 top-4"><span className="sr-only">{t("language")}</span><select aria-label={t("language")} value={language} onChange={(event) => setLanguage(event.target.value as typeof language)} className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-700">{languageOptions.map((option) => <option key={option.code} value={option.code}>{option.nativeName}</option>)}</select></label>
      <section className="w-full max-w-md">
        <div className="mb-8 flex items-center justify-center gap-3">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-brand-600 text-white"><Boxes size={25} /></div>
          <div><p className="text-xl font-bold tracking-tight text-slate-950">StockFlow<span className="text-brand-600">AI</span></p><p className="text-[11px] font-semibold tracking-[0.16em] text-slate-400">BUSINESS WORKSPACE</p></div>
        </div>
        <div className="card p-7 sm:p-8">
          <div className="mb-7"><div className="mb-4 inline-flex rounded-xl bg-brand-50 p-3 text-brand-600"><LockKeyhole size={21} /></div><h1 className="text-2xl font-semibold tracking-tight text-slate-950">{t("signInTitle")}</h1><p className="mt-2 text-sm text-slate-500">{t("signInDescription")}</p></div>
          <form onSubmit={handleSubmit} className="space-y-5">
            <div><label htmlFor="email" className="mb-2 block text-sm font-medium text-slate-700">{t("emailAddress")}</label><input id="email" type="email" autoComplete="username" required value={email} onChange={(event) => setEmail(event.target.value)} placeholder="you@company.com" className="w-full rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none transition focus:border-brand-500 focus:ring-4 focus:ring-brand-100" /></div>
            <div><label htmlFor="password" className="mb-2 block text-sm font-medium text-slate-700">{t("password")}</label><div className="relative"><input id="password" type={showPassword ? "text" : "password"} autoComplete="current-password" required value={password} onChange={(event) => setPassword(event.target.value)} placeholder="Enter your password" className="w-full rounded-xl border border-slate-200 bg-white px-4 py-3 pr-12 text-sm outline-none transition focus:border-brand-500 focus:ring-4 focus:ring-brand-100" /><button type="button" aria-label={showPassword ? t("hidePassword") : t("showPassword")} onClick={() => setShowPassword((value) => !value)} className="absolute inset-y-0 right-3 text-slate-400 hover:text-slate-700">{showPassword ? <EyeOff size={18} /> : <Eye size={18} />}</button></div></div>
            {error && <p role="alert" className="rounded-xl border border-rose-100 bg-rose-50 px-3 py-2.5 text-sm text-rose-700">{error}</p>}
            <button type="submit" disabled={submitting} className="btn-primary w-full py-3 disabled:cursor-not-allowed disabled:opacity-60">{submitting ? t("signingIn") : t("signIn")}</button>
          </form>
        </div>
        <p className="mt-6 text-center text-xs text-slate-400">{t("secureAccess")}</p>
      </section>
    </main>
  );
}
