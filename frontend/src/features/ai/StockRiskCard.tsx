import { useQuery } from "@tanstack/react-query";
import { Sparkles } from "lucide-react";
import { Link } from "react-router-dom";
import { erpApi } from "../../lib/erpApi";
import { useLanguage } from "../../lib/i18n";
import { queryKeys } from "../../lib/queryKeys";
import type { ReplenishmentReport } from "./replenishment";

/** Small dashboard card; shares its cache with the AI insights page and never breaks the dashboard. */
export default function StockRiskCard() {
  const { t } = useLanguage();
  const query = useQuery({
    queryKey: queryKeys.ai.replenishment,
    queryFn: () => erpApi.ai.replenishment<ReplenishmentReport>(),
    retry: false,
  });
  const summary = query.data?.summary;

  return (
    <section className="card flex flex-col gap-4 p-5 sm:flex-row sm:items-center sm:justify-between sm:p-6">
      <div className="flex items-center gap-3">
        <span className="rounded-xl bg-brand-50 p-2.5 text-brand-600">
          <Sparkles size={18} />
        </span>
        <div>
          <h2 className="font-semibold text-slate-900">{t("ai.dashboard.title")}</h2>
          {query.isLoading ? (
            <p className="mt-1 text-sm text-slate-500">{t("ai.dashboard.loading")}</p>
          ) : query.isError || !summary ? (
            <p className="mt-1 text-sm text-slate-400">{t("ai.dashboard.unavailable")}</p>
          ) : (
            <p className="mt-1 flex flex-wrap gap-x-4 gap-y-1 text-sm text-slate-600">
              <span>
                <strong className="text-lg text-rose-600">{summary.high_risk}</strong> {t("ai.dashboard.highRisk")}
              </span>
              <span>
                <strong className="text-lg text-slate-900">{summary.suggested_lines}</strong> {t("ai.dashboard.lines")}
              </span>
            </p>
          )}
        </div>
      </div>
      <Link to="/ai" className="btn-secondary self-start sm:self-auto">
        {t("ai.dashboard.open")}
      </Link>
    </section>
  );
}
