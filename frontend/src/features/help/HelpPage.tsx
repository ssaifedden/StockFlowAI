import { BookOpen, LifeBuoy } from "lucide-react";
import { useLanguage } from "../../lib/i18n";

export default function HelpPage() {
  const { t } = useLanguage();
  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-950">{t("help.title")}</h1>
        <p className="mt-1 text-sm text-slate-500">{t("help.intro")}</p>
      </div>
      <section className="card flex gap-4 p-6">
        <BookOpen className="shrink-0 text-brand-600" size={22} />
        <div>
          <h2 className="font-semibold text-slate-900">{t("help.quickStart")}</h2>
          <p className="mt-2 text-sm leading-6 text-slate-600">{t("help.quickStartText")}</p>
        </div>
      </section>
      <section className="card flex gap-4 p-6">
        <LifeBuoy className="shrink-0 text-brand-600" size={22} />
        <div>
          <h2 className="font-semibold text-slate-900">{t("help.support")}</h2>
          <p className="mt-2 text-sm leading-6 text-slate-600">{t("help.supportText")}</p>
        </div>
      </section>
    </div>
  );
}
