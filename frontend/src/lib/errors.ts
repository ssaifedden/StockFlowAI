import axios from "axios";
import { translate } from "./i18n";

/**
 * Turn any API error into one readable sentence.
 *
 * Handles DRF shapes (`{detail}`, `{error}`, `{field: ["msg"]}`,
 * `{non_field_errors: [...]}`), network failures and gateway/service outages.
 */
export function apiErrorMessage(error: unknown, fallback = translate("error.generic")): string {
  if (!axios.isAxiosError(error)) return error instanceof Error && error.message ? error.message : fallback;
  if (!error.response) {
    return error.code === "ECONNABORTED" ? translate("error.timeout") : translate("error.network");
  }
  const { status } = error.response;
  if (status === 429) {
    // DRF's throttling message is English only; Retry-After gives the wait in seconds.
    const seconds = Number(error.response.headers?.["retry-after"]) || 60;
    return translate("error.429", { seconds });
  }
  const message = firstMessage(error.response.data);
  if (message) return message;
  if (status === 401) return translate("error.401");
  if (status === 403) return translate("error.403");
  if (status === 404) return translate("error.404");
  if (status === 502 || status === 503 || status === 504) {
    return translate("error.unavailable");
  }
  return translate("error.http", { message: fallback, status });
}

function firstMessage(data: unknown, field?: string): string | null {
  if (typeof data === "string") {
    // HTML error pages from proxies are not useful to show.
    return data && !data.trimStart().startsWith("<") ? withField(field, data) : null;
  }
  if (Array.isArray(data)) return data.length ? firstMessage(data[0], field) : null;
  if (data && typeof data === "object") {
    const record = data as Record<string, unknown>;
    for (const key of ["detail", "error", "message", "non_field_errors"]) {
      const value = firstMessage(record[key], field);
      if (value) return value;
    }
    for (const [key, value] of Object.entries(record)) {
      const nested = firstMessage(value, key);
      if (nested) return nested;
    }
  }
  return null;
}

function withField(field: string | undefined, message: string): string {
  if (!field || ["detail", "error", "message", "non_field_errors"].includes(field)) return message;
  const label = field.replaceAll("_", " ");
  return `${label.charAt(0).toUpperCase()}${label.slice(1)}: ${message}`;
}
