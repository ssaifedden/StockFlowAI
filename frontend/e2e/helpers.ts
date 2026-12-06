import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { expect, type Page } from "@playwright/test";

export type Role = "ADMIN" | "MANAGER" | "EMPLOYEE";

/** Account of one role, from E2E_EMAIL/E2E_PASSWORD or the file written by `seed_demo_company`. */
export function credentials(role: Role = (process.env.E2E_ROLE as Role) ?? "MANAGER"): {
  email: string;
  password: string;
} {
  if (process.env.E2E_EMAIL && process.env.E2E_PASSWORD) {
    return { email: process.env.E2E_EMAIL, password: process.env.E2E_PASSWORD };
  }
  const file =
    process.env.E2E_CREDENTIALS_FILE ??
    resolve(fileURLToPath(new URL("../../test-users-credentials.txt", import.meta.url)));
  const block = readFileSync(file, "utf-8")
    .split(/\r?\n\r?\n/)
    .find((part) => part.includes(`ROLE: ${role}`));
  const email = block?.match(/^EMAIL:\s*(\S+)/m)?.[1];
  const password = block?.match(/^PASSWORD:\s*(\S+)/m)?.[1];
  if (!email || !password) throw new Error(`No ${role} account in ${file}; set E2E_EMAIL and E2E_PASSWORD.`);
  return { email, password };
}

/** Calls the API from the page with the signed-in user's token. */
export async function api<T>(page: Page, path: string): Promise<T> {
  return page.evaluate(async (url) => {
    const token = localStorage.getItem("stockflow.accessToken");
    const response = await fetch(url, { headers: { Authorization: `Token ${token}` } });
    if (!response.ok) throw new Error(`${url} -> ${response.status}`);
    return response.json();
  }, `/api${path}`);
}

export type Paged<T> = T[] | { results: T[] };
export const rows = <T>(data: Paged<T>): T[] => (Array.isArray(data) ? data : data.results);

export async function signIn(page: Page, role?: Role) {
  const { email, password } = credentials(role);
  await page.addInitScript(() => localStorage.setItem("stockflow-language", "en"));
  await page.goto("/login");
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  // Login is rate limited (5 per minute): when the suite signs in often, wait as the message says.
  for (let attempt = 0; attempt < 4; attempt += 1) {
    await page.getByRole("button", { name: "Sign in" }).click();
    const throttled = page.getByText(/^Too many attempts\. Try again in (\d+) seconds\.$/);
    const outcome = await Promise.race([
      page.waitForURL((url) => !url.pathname.startsWith("/login"), { timeout: 30_000 }).then(() => "in"),
      throttled.waitFor({ timeout: 30_000 }).then(() => "throttled"),
    ]);
    if (outcome === "in") break;
    const seconds = Number((await throttled.textContent())?.match(/\d+/)?.[0] ?? 60);
    await page.waitForTimeout((seconds + 1) * 1000);
  }
  await expect(page).not.toHaveURL(/\/login/);
}

/** Collects failed API calls so a red run says which service answered what. */
export function watchApiErrors(page: Page): string[] {
  const failed: string[] = [];
  page.on("response", (response) => {
    if (response.url().includes("/api/") && response.status() >= 400) {
      failed.push(`${response.request().method()} ${new URL(response.url()).pathname} -> ${response.status()}`);
    }
  });
  return failed;
}
