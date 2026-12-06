/**
 * The main business flow, through the real UI and every service behind the gateway:
 * sign in → draft sales order → confirm (stock saga) → issue invoice → record payment
 * → the dashboard (Reporting, fed by events) counts the new invoice and payment.
 */
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { expect, test, type Page } from "@playwright/test";

function credentials(): { email: string; password: string } {
  if (process.env.E2E_EMAIL && process.env.E2E_PASSWORD) {
    return { email: process.env.E2E_EMAIL, password: process.env.E2E_PASSWORD };
  }
  // Fallback: the file written by `seed_demo_company` (never committed).
  const role = process.env.E2E_ROLE ?? "MANAGER";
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
async function api<T>(page: Page, path: string): Promise<T> {
  return page.evaluate(async (url) => {
    const token = localStorage.getItem("stockflow.accessToken");
    const response = await fetch(url, { headers: { Authorization: `Token ${token}` } });
    if (!response.ok) throw new Error(`${url} -> ${response.status}`);
    return response.json();
  }, `/api${path}`);
}

type Page_<T> = T[] | { results: T[] };
const rows = <T>(data: Page_<T>): T[] => (Array.isArray(data) ? data : data.results);

interface Dashboard {
  sales: { invoice_count: number; invoiced: number; collected: number };
}

test("sales order to paid invoice, reflected on the dashboard", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("stockflow-language", "en"));
  // Failed API calls are listed in the report, which makes a red run easy to read.
  const failedCalls: string[] = [];
  page.on("response", (response) => {
    if (response.url().includes("/api/") && response.status() >= 400) {
      failedCalls.push(`${response.request().method()} ${response.url()} -> ${response.status()}`);
    }
  });

  // 1. Sign in.
  const { email, password } = credentials();
  await page.goto("/login");
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).not.toHaveURL(/\/login/);

  const before = await api<Dashboard>(page, "/reports/dashboard/");

  // Pick a product with stock in the default warehouse, so the stock saga can succeed.
  const warehouses = rows(await api<Page_<{ id: number; is_default: boolean }>>(page, "/inventory/warehouses/"));
  const defaultWarehouse = warehouses.find((warehouse) => warehouse.is_default);
  expect(defaultWarehouse, "a default warehouse").toBeTruthy();
  const balances = rows(
    await api<Page_<{ product_id: number; quantity: string }>>(
      page,
      `/inventory/stock-balances/?warehouse_id=${defaultWarehouse!.id}`,
    ),
  );
  const stocked = balances.find((balance) => Number(balance.quantity) >= 5);
  expect(stocked, "a product with at least 5 units in stock").toBeTruthy();

  // 2. Draft sales order.
  await page.goto("/sales");
  const newOrder = page.getByRole("button", { name: "New sales order" });
  try {
    await expect(newOrder).toBeEnabled({ timeout: 30_000 }); // needs customers and products
  } catch (error) {
    throw new Error(`New sales order stayed disabled. Failed API calls: ${failedCalls.join(" | ")}`, {
      cause: error,
    });
  }
  await newOrder.click();
  const dialog = page.getByRole("dialog");
  const customer = dialog.getByLabel("Customer");
  await expect(customer.locator("option").nth(1)).toBeAttached();
  await customer.selectOption({ index: 1 });
  const orderNumber = await dialog.getByLabel("Order number").inputValue();
  await dialog.getByLabel("Product", { exact: true }).selectOption(String(stocked!.product_id));
  await dialog.getByLabel("Quantity", { exact: true }).fill("2");
  await expect(dialog.getByLabel("Unit price", { exact: true })).not.toHaveValue("");
  await dialog.getByRole("button", { name: "Create draft order" }).click();
  await expect(dialog).toBeHidden();

  const row = page.getByRole("row").filter({ hasText: orderNumber });
  await expect(row).toContainText("Draft");

  // 3. Confirm: Sales asks Inventory to deduct stock (saga), then the order becomes CONFIRMED.
  await row.getByTitle("Confirm order").click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Confirm", exact: true }).click();
  await expect(async () => {
    await page.reload();
    await expect(page.getByRole("row").filter({ hasText: orderNumber }).getByTitle("Issue invoice")).toBeVisible({
      timeout: 2_000,
    });
  }).toPass({ timeout: 60_000 });

  // 4. Issue the invoice; its number and total come from the API response.
  const invoiceResponse = page.waitForResponse(
    (response) => response.url().endsWith("/invoice/") && response.request().method() === "POST",
  );
  await page.getByRole("row").filter({ hasText: orderNumber }).getByTitle("Issue invoice").click();
  const invoice = (await (await invoiceResponse).json()) as { invoice_number: string; total: string };
  expect(invoice.invoice_number).toBeTruthy();
  const total = Number(invoice.total);
  expect(total).toBeGreaterThan(0);

  // 5. Record the full payment.
  await page.goto("/payments");
  const invoiceRow = page.getByRole("row").filter({ hasText: invoice.invoice_number });
  await invoiceRow.getByRole("button", { name: "Payment" }).click();
  const paymentDialog = page.getByRole("dialog");
  await expect(paymentDialog.getByLabel("Amount (MAD)")).toHaveValue(/\d/);
  await paymentDialog.getByRole("button", { name: "Record payment" }).click();
  await expect(paymentDialog).toBeHidden();
  await expect(invoiceRow).toContainText("Paid");

  // 6. Reporting receives the events and the dashboard counts them.
  await expect
    .poll(
      async () => {
        const after = await api<Dashboard>(page, "/reports/dashboard/");
        return [
          after.sales.invoice_count - before.sales.invoice_count,
          Math.round((after.sales.invoiced - before.sales.invoiced) * 100) / 100,
          Math.round((after.sales.collected - before.sales.collected) * 100) / 100,
        ];
      },
      { timeout: 60_000, intervals: [1_000, 2_000, 5_000] },
    )
    .toEqual([1, total, total]);

  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
});
