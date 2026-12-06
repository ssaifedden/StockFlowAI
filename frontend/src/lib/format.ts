/** Shared display helpers so every page formats money and dates the same way, in the UI language. */
import { currentIntlLocale } from "./i18n";

export function formatMoney(value: string | number | null | undefined, currency = "MAD"): string {
  const amount = Number(value ?? 0);
  return (Number.isFinite(amount) ? amount : 0).toLocaleString(currentIntlLocale(), {
    style: "currency",
    currency: currency || "MAD",
    maximumFractionDigits: 2,
  });
}

export function formatNumber(value: string | number | null | undefined): string {
  const amount = Number(value ?? 0);
  return (Number.isFinite(amount) ? amount : 0).toLocaleString(currentIntlLocale());
}

/** `YYYY-MM-DD` in the user's local calendar (not UTC). */
export function localDateValue(date: Date): string {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

export function formatDateTime(value: string | null | undefined): string {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? value
    : new Intl.DateTimeFormat(currentIntlLocale(), { dateStyle: "medium", timeStyle: "short" }).format(date);
}

export function formatDate(value: Date, options: Intl.DateTimeFormatOptions): string {
  return new Intl.DateTimeFormat(currentIntlLocale(), options).format(value);
}

/** `actual - expected` with an explicit sign ("+3.00", "-1"), or null when either side is not a number. */
export function formatSignedDifference(
  actual: string | number | null | undefined,
  expected: string | number | null | undefined,
  minimumFractionDigits = 2,
  maximumFractionDigits = minimumFractionDigits,
): string | null {
  const a = Number(actual);
  const b = Number(expected);
  if (actual === null || actual === undefined || expected === null || expected === undefined) return null;
  if (!Number.isFinite(a) || !Number.isFinite(b)) return null;
  const factor = 10 ** maximumFractionDigits;
  const difference = Math.round((a - b) * factor) / factor;
  return difference.toLocaleString(currentIntlLocale(), {
    signDisplay: "exceptZero",
    minimumFractionDigits,
    maximumFractionDigits,
  });
}
