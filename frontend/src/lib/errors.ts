import axios from "axios";

/**
 * Turn any API error into one readable sentence.
 *
 * Handles DRF shapes (`{detail}`, `{error}`, `{field: ["msg"]}`,
 * `{non_field_errors: [...]}`), network failures and gateway/service outages.
 */
export function apiErrorMessage(error: unknown, fallback = "Something went wrong. Please try again."): string {
  if (!axios.isAxiosError(error)) return error instanceof Error && error.message ? error.message : fallback;
  if (!error.response) {
    return error.code === "ECONNABORTED"
      ? "The server took too long to respond. Please try again."
      : "Cannot reach the StockFlowAI API gateway. Check that the services are running.";
  }
  const { status } = error.response;
  const message = firstMessage(error.response.data);
  if (message) return message;
  if (status === 401) return "Your session has expired. Sign in again.";
  if (status === 403) return "Your account does not have permission for this action.";
  if (status === 404) return "The requested record was not found.";
  if (status === 502 || status === 503 || status === 504) {
    return "A StockFlowAI service is temporarily unavailable. Please retry in a moment.";
  }
  return `${fallback} (HTTP ${status})`;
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
