import { Languages, Check } from "lucide-react";
import { languageOptions, useI18n } from "../../i18n/I18nProvider";

export default function SettingsPage() {
  const { language, setLanguage, t } = useI18n();
  return <div className="mx-auto max-w-3xl space-y-6">
    <header>
      <p className="text-sm font-medium text-slate-500">{t("preferences")}</p>
      <h1 className="mt-1 text-2xl font-semibold tracking-tight text-slate-950">{t("settingsTitle")}</h1>
      <p className="mt-1 text-sm text-slate-500">{t("settingsSubtitle")}</p>
    </header>
    <section className="card p-5 sm:p-6">
      <div className="flex items-start gap-3">
        <span className="rounded-xl bg-brand-50 p-3 text-brand-600"><Languages size={20}/></span>
        <div><h2 className="font-semibold text-slate-900">{t("language")}</h2><p className="mt-1 text-sm text-slate-500">{t("languageDescription")}</p></div>
      </div>
      <div className="mt-5 grid gap-3 sm:grid-cols-2">
        {languageOptions.map((option) => {
          const selected = language === option.code;
          return <button key={option.code} type="button" onClick={() => setLanguage(option.code)} aria-pressed={selected}
            className={`flex items-center justify-between rounded-xl border p-4 text-start transition ${selected ? "border-brand-500 bg-brand-50 ring-2 ring-brand-100" : "border-slate-200 hover:border-brand-200 hover:bg-slate-50"}`}>
            <span><span className="block text-sm font-semibold text-slate-900">{option.nativeName}</span><span className="mt-1 block text-xs text-slate-500">{option.label}</span></span>
            {selected && <Check size={18} className="text-brand-600"/>}
          </button>;
        })}
      </div>
      <p role="status" className="mt-4 text-xs text-slate-400">{t("languageSaved")}</p>
    </section>
  </div>;
}
