/**
 * A whole working session, through the real UI and every service behind the gateway:
 *  1. each role signs in, opens every page it is allowed to see, sees no error, and signs out;
 *  2. a company only ever sees its own data;
 *  3. the AI proposal becomes a draft purchase order, which is submitted, approved and received,
 *     and the stock goes up.
 * Screenshots of every page are saved in test-results/tour/.
 */
import { expect, test, type Page } from "@playwright/test";
import { api, rows, signIn, watchApiErrors, type Paged, type Role } from "./helpers";

test.describe.configure({ mode: "serial" });

const PAGES: { path: string; permission?: string }[] = [
  { path: "/" },
  { path: "/products", permission: "VIEW_PRODUCTS" },
  { path: "/inventory", permission: "VIEW_STOCK" },
  { path: "/stock-operations", permission: "VIEW_STOCK" },
  { path: "/warehouses", permission: "VIEW_STOCK" },
  { path: "/customers", permission: "VIEW_CUSTOMERS" },
  { path: "/suppliers", permission: "VIEW_SUPPLIERS" },
  { path: "/sales", permission: "VIEW_SALES" },
  { path: "/payments", permission: "VIEW_INVOICES" },
  { path: "/purchases", permission: "VIEW_PURCHASES" },
  { path: "/supplier-returns", permission: "VIEW_PURCHASES" },
  { path: "/documents", permission: "VIEW_DOCUMENTS" },
  { path: "/reports", permission: "VIEW_REPORTS" },
  { path: "/ai", permission: "VIEW_STOCK" },
  { path: "/audit", permission: "VIEW_AUDIT_LOGS" },
  { path: "/users", permission: "MANAGE_USERS" },
  { path: "/settings" },
  { path: "/help" },
];

async function permissions(page: Page): Promise<Set<string>> {
  const me = await api<{ permissions: string[] }>(page, "/auth/me/");
  return new Set(me.permissions);
}

async function signOut(page: Page) {
  await page.getByRole("button", { name: "Sign out" }).filter({ visible: true }).first().click();
  await expect(page).toHaveURL(/\/login/);
}

for (const role of ["ADMIN", "MANAGER", "EMPLOYEE"] as Role[]) {
  test(`${role}: every allowed page opens without errors, then sign out`, async ({ page }) => {
    const failed = watchApiErrors(page);
    const pageErrors: string[] = [];
    page.on("pageerror", (error) => pageErrors.push(error.message));

    await signIn(page, role);
    const granted = await permissions(page);
    expect(granted.size, "the session carries permissions").toBeGreaterThan(0);

    for (const { path, permission } of PAGES) {
      const allowed = !permission || granted.has(permission);
      const link = page.locator(`nav a[href="${path}"]`);
      if (path !== "/settings" && path !== "/help") {
        await expect(link.first(), `menu entry ${path} for ${role}`).toHaveCount(allowed ? 1 : 0);
      }
      if (!allowed) continue;
      const before = failed.length;
      await page.goto(path);
      await expect(page.getByRole("heading", { level: 1 }).first(), `heading on ${path}`).toBeVisible();
      await expect(page.getByText("This page could not be displayed")).toHaveCount(0);
      await page.waitForLoadState("networkidle");
      await expect(page.getByText(/^Loading/).first()).toBeHidden({ timeout: 30_000 });
      expect(failed.slice(before), `API errors on ${path}`).toEqual([]);
      await page.screenshot({ path: `test-results/tour/${role.toLowerCase()}${path.replace(/\//g, "_")}.png` });
    }
    expect(pageErrors, "uncaught errors in the browser").toEqual([]);

    // Signing out ends the session on the server too: the old token no longer works.
    const token = await page.evaluate(() => localStorage.getItem("stockflow.accessToken"));
    await signOut(page);
    await page.goto("/");
    await expect(page).toHaveURL(/\/login/);
    const status = await page.evaluate(
      async (value) => (await fetch("/api/auth/me/", { headers: { Authorization: `Token ${value}` } })).status,
      token,
    );
    expect(status).toBe(401);
  });
}

test("a company sees only its own data", async ({ page }) => {
  await signIn(page, "ADMIN");
  const me = await api<{ company_id: number | null }>(page, "/auth/me/");
  expect(me.company_id, "company of the signed-in user").toBeTruthy();
  const products = rows(await api<Paged<{ id: number; sku: string }>>(page, "/catalog/products/?page_size=500"));
  expect(products.length).toBeGreaterThan(0);
  // Every SKU of a demo company starts with that company's own prefix (ZT- or AH-).
  expect(new Set(products.map((product) => product.sku.slice(0, 3))).size).toBe(1);
  // Asking for every product id one by one: only the company's own ones answer, the others are 404.
  const own = new Set(products.map((product) => product.id));
  const highest = Math.max(...own) + 30;
  const readable = await page.evaluate(async (last) => {
    const token = localStorage.getItem("stockflow.accessToken");
    const found: number[] = [];
    for (let id = 1; id <= last; id += 1) {
      const response = await fetch(`/api/catalog/products/${id}/`, { headers: { Authorization: `Token ${token}` } });
      if (response.ok) found.push(id);
      else if (response.status !== 404) throw new Error(`product ${id} -> ${response.status}`);
    }
    return found;
  }, highest);
  expect(
    readable.filter((id) => !own.has(id)),
    "other companies' products readable",
  ).toEqual([]);
  expect(readable.length).toBe(own.size);
  await signOut(page);
});

interface Balance {
  product_id: number;
  quantity: string;
}

test("AI proposal → draft purchase order → submitted, approved, received → stock goes up", async ({ page }) => {
  const failed = watchApiErrors(page);
  await signIn(page, "MANAGER");
  await page.goto("/ai");
  const toOrder = page.getByRole("button", { name: /^To order \(\d+\)$/ });
  await expect(toOrder).toBeVisible({ timeout: 60_000 });
  const count = Number((await toOrder.textContent())?.match(/\d+/)?.[0] ?? 0);
  test.skip(count === 0, "No product needs ordering in this company today.");
  await toOrder.click();

  const warehouses = rows(await api<Paged<{ id: number; is_default: boolean }>>(page, "/inventory/warehouses/"));
  const central = warehouses.find((warehouse) => warehouse.is_default)!;
  const stockOf = async () =>
    new Map(
      rows(await api<Paged<Balance>>(page, `/inventory/stock-balances/?warehouse_id=${central.id}&page_size=500`)).map(
        (balance) => [balance.product_id, Number(balance.quantity)],
      ),
    );
  const before = await stockOf();

  const create = page.getByRole("button", { name: "Create draft purchase orders" });
  await expect(create).toBeEnabled();
  const responses: Promise<unknown>[] = [];
  page.on("response", (response) => {
    if (response.url().endsWith("/api/purchases/orders/") && response.request().method() === "POST") {
      responses.push(response.json());
    }
  });
  await create.click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Create drafts" }).click();
  await expect(page.getByText(/^Draft purchase orders created:/)).toBeVisible({ timeout: 30_000 });
  const orders = (await Promise.all(responses)) as {
    order_number: string;
    items: { product_id: number; quantity: string }[];
  }[];
  expect(orders.length).toBeGreaterThan(0);
  const order = orders[0];

  await page.goto("/purchases");
  const row = () => page.getByRole("row").filter({ hasText: order.order_number });
  await expect(row()).toContainText("Draft");
  await row().getByRole("button", { name: "Submit" }).click();
  await expect(row()).toContainText("Submitted");
  await row().getByRole("button", { name: "Approve" }).click();
  await expect(row()).toContainText("Approved");
  await row().getByTitle("Receive goods").click();
  const dialog = page.getByRole("dialog");
  await dialog.getByRole("button", { name: "Post goods receipt" }).click();
  await expect(dialog).toBeHidden({ timeout: 30_000 });
  await expect(row()).toContainText("Received", { timeout: 30_000 });

  await expect
    .poll(
      async () => {
        const after = await stockOf();
        return order.items.every(
          (item) => (after.get(item.product_id) ?? 0) - (before.get(item.product_id) ?? 0) === Number(item.quantity),
        );
      },
      { timeout: 60_000 },
    )
    .toBe(true);
  expect(failed, "API errors during the flow").toEqual([]);
  await signOut(page);
});
