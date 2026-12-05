import { Bar, CartesianGrid, ComposedChart, Legend, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useLanguage } from "../../lib/i18n";
import { formatDate, formatMoney, localDateValue } from "../../lib/format";
import { currentIntlLocale } from "../../lib/i18n";

export interface TrendRow {
  period: string;
  invoiced: string;
  collected: string;
}

interface ChartPoint {
  day: string;
  invoiced: number;
  collected: number;
}

/** The API only returns days with activity; fill the whole window with zeros so bars keep a daily width. */
export function fillDays(rows: TrendRow[], start: Date, days: number): ChartPoint[] {
  const byDay = new Map(rows.map((row) => [row.period.slice(0, 10), row]));
  return Array.from({ length: days }, (_, index) => {
    const date = new Date(start);
    date.setDate(start.getDate() + index);
    const key = localDateValue(date);
    const row = byDay.get(key);
    return { day: key, invoiced: Number(row?.invoiced ?? 0), collected: Number(row?.collected ?? 0) };
  });
}

function shortDay(day: string) {
  const [year, month, date] = day.split("-").map(Number);
  return formatDate(new Date(year, month - 1, date), { day: "numeric", month: "short" });
}

function compact(value: number) {
  return new Intl.NumberFormat(currentIntlLocale(), { notation: "compact", maximumFractionDigits: 1 }).format(value);
}

export default function RevenueChart({ data }: { data: ChartPoint[] }) {
  const { t, isRtl } = useLanguage();
  return (
    <div className="mt-6 h-64" dir="ltr">
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 8 }}>
          <CartesianGrid vertical={false} stroke="#f1f5f9" />
          <XAxis
            dataKey="day"
            reversed={isRtl}
            tickFormatter={shortDay}
            tick={{ fontSize: 11, fill: "#94a3b8" }}
            tickLine={false}
            axisLine={{ stroke: "#e2e8f0" }}
            interval="preserveStartEnd"
            minTickGap={24}
          />
          <YAxis
            orientation={isRtl ? "right" : "left"}
            tickFormatter={compact}
            tick={{ fontSize: 11, fill: "#94a3b8" }}
            tickLine={false}
            axisLine={false}
            width={44}
          />
          <Tooltip
            cursor={{ fill: "#eff6ff" }}
            labelFormatter={(label) => shortDay(String(label))}
            formatter={(value, name) => [formatMoney(Number(value)), String(name)]}
            contentStyle={{ borderRadius: 12, borderColor: "#e2e8f0", fontSize: 12 }}
          />
          <Legend iconType="circle" iconSize={8} wrapperStyle={{ fontSize: 12 }} />
          <Bar
            dataKey="invoiced"
            name={t("dashboard.seriesInvoiced")}
            fill="#2563eb"
            radius={[4, 4, 0, 0]}
            maxBarSize={18}
          />
          <Line
            dataKey="collected"
            name={t("dashboard.seriesCollected")}
            type="monotone"
            stroke="#10b981"
            strokeWidth={2}
            dot={false}
          />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}
