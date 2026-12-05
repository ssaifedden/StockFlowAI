import type { AuthUser } from "./types";

const TOKEN_KEY = "stockflow.accessToken";
const USER_KEY = "stockflow.user";

export function getAccessToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function getStoredUser(): AuthUser | null {
  const raw = localStorage.getItem(USER_KEY);
  if (!raw) return null;
  try {
    const value: unknown = JSON.parse(raw);
    if (
      typeof value === "object" &&
      value !== null &&
      "id" in value &&
      typeof value.id === "number" &&
      "email" in value &&
      typeof value.email === "string" &&
      "full_name" in value &&
      typeof value.full_name === "string" &&
      "company_id" in value &&
      (typeof value.company_id === "number" || value.company_id === null) &&
      (!("permissions" in value) || isStringArray(value.permissions)) &&
      (!("roles" in value) || isStringArray(value.roles))
    )
      return value as AuthUser;
  } catch {
    // Invalid persisted data is discarded below.
  }
  localStorage.removeItem(USER_KEY);
  return null;
}

function isStringArray(value: unknown): value is string[] {
  return Array.isArray(value) && value.every((item) => typeof item === "string");
}

export function storeSession(token: string, user: AuthUser): void {
  localStorage.setItem(TOKEN_KEY, token);
  localStorage.setItem(USER_KEY, JSON.stringify(user));
}

export function clearStoredSession(): void {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(USER_KEY);
}
