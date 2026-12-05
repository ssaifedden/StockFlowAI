import { Globe2, Monitor, Languages } from "lucide-react";
import { LanguageSwitcher, useLanguage } from "../../lib/i18n";

export default function SettingsPage() {
  const { t } = useLanguage();
  return <div className="mx-auto max-w-3xl space-y-6">
    <div><p className="text-sm font-medium text-slate-500">{t("workspace")}</p><h1 className="mt-1 text-2xl font-semibold tracking-tight text-slate-950">{t("settings")}</h1><p className="mt-1 text-sm text-slate-500">{t("preferences")}</p></div>
    <section className="card divide-y divide-slate-100">
      <div className="flex items-start gap-4 p-5"><span className="rounded-xl bg-brand-50 p-3 text-brand-600"><Languages size={20}/></span><div className="min-w-0 flex-1"><h2 className="font-semibold text-slate-900">{t("language")}</h2><p className="mt-1 text-sm text-slate-500">Choose the language used by the workspace navigation and settings.</p><div className="mt-4"><LanguageSwitcher/></div></div></div>
      <div className="flex items-start gap-4 p-5"><span className="rounded-xl bg-brand-50 p-3 text-brand-600"><Monitor size={20}/></span><div><h2 className="font-semibold text-slate-900">{t("appearance")}</h2><p className="mt-1 text-sm text-slate-500">{t("light")} · {t("system")}</p><p className="mt-2 text-xs text-slate-400">Theme controls are not connected yet.</p></div></div>
      <div className="flex items-start gap-4 p-5"><span className="rounded-xl bg-brand-50 p-3 text-brand-600"><Globe2 size={20}/></span><div><h2 className="font-semibold text-slate-900">Regional format</h2><p className="mt-1 text-sm text-slate-500">Currency: MAD · Date format follows the selected language and browser locale.</p></div></div>
    </section>
  </div>;
}
