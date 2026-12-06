import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { LanguageProvider } from "../../lib/i18n";
import AlertsBell from "./AlertsBell";
import type { AlertsResponse } from "./types";

const can = vi.fn<(permission?: string) => boolean>();
vi.mock("../auth/AuthContext", () => ({ useAuth: () => ({ can, user: { id: 1 } }) }));

const api = vi.hoisted(() => ({
  inventory: vi.fn<() => Promise<AlertsResponse>>(),
  sales: vi.fn<() => Promise<AlertsResponse>>(),
  purchases: vi.fn<() => Promise<AlertsResponse>>(),
}));
vi.mock("../../lib/erpApi", () => ({
  erpApi: {
    inventory: { alerts: api.inventory },
    sales: { alerts: api.sales },
    purchases: { alerts: api.purchases },
    catalog: { products: { list: () => Promise.resolve([{ id: 7, name: "Olive oil", sku: "OIL-1" }]) } },
    crm: { suppliers: { list: () => Promise.resolve([]) } },
  },
}));

const inventory: AlertsResponse = {
  service: "inventory",
  generated_at: "2026-12-06T09:00:00Z",
  count: 2,
  alerts: [
    {
      id: "low-stock-1",
      type: "LOW_STOCK",
      severity: "MEDIUM",
      since: "2026-12-01",
      link: "/inventory",
      data: { product_id: 7, warehouse_name: "Main", quantity: "2", minimum_stock: "5" },
    },
    {
      id: "out-of-stock-2",
      type: "OUT_OF_STOCK",
      severity: "HIGH",
      since: "2026-12-02",
      link: "/inventory",
      data: { product_id: 8, warehouse_name: "Main", quantity: "0", minimum_stock: "5" },
    },
  ],
};

function renderBell() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <LanguageProvider>
        <MemoryRouter>
          <AlertsBell />
          <p>outside</p>
        </MemoryRouter>
      </LanguageProvider>
    </QueryClientProvider>,
  );
}

describe("AlertsBell", () => {
  beforeEach(() => {
    can.mockReset();
    Object.values(api).forEach((fn) => fn.mockReset());
  });

  it("queries only permitted services and shows a red badge for HIGH alerts", async () => {
    can.mockImplementation((p) => p === "VIEW_STOCK");
    api.inventory.mockResolvedValue(inventory);
    renderBell();
    const badge = await screen.findByTestId("alerts-badge");
    expect(badge).toHaveTextContent("2");
    expect(badge.className).toContain("bg-rose-600");
    expect(api.sales).not.toHaveBeenCalled();
    expect(api.purchases).not.toHaveBeenCalled();
  });

  it("lists alerts, dismisses them and closes on Escape", async () => {
    can.mockReturnValue(true);
    api.inventory.mockResolvedValue(inventory);
    api.sales.mockRejectedValue(new Error("down"));
    api.purchases.mockResolvedValue({ ...inventory, service: "purchases", count: 0, alerts: [] });
    renderBell();
    await screen.findByTestId("alerts-badge");
    const bell = screen.getByRole("button", { name: /Alerts, 2 open/ });

    fireEvent.click(bell);
    const dialog = screen.getByRole("dialog", { name: "Alerts" });
    expect(dialog).toHaveFocus();
    await waitFor(() => expect(within(dialog).getByText(/Olive oil \(OIL-1\) is running low/)).toBeInTheDocument());
    const items = within(dialog).getAllByRole("listitem");
    expect(items[0]).toHaveTextContent("#8 is out of stock");
    expect(await within(dialog).findByText("Invoice alerts could not be loaded.")).toBeInTheDocument();

    fireEvent.click(within(items[0]).getByRole("button", { name: /Dismiss alert/ }));
    expect(screen.getByTestId("alerts-badge")).toHaveTextContent("1");
    expect(screen.getByTestId("alerts-badge").className).toContain("bg-amber-500");
    expect(JSON.parse(localStorage.getItem("stockflow-dismissed-alerts:1") ?? "[]")).toEqual([
      "inventory:out-of-stock-2",
    ]);

    act(() => void fireEvent.keyDown(document, { key: "Escape" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(bell).toHaveFocus();
  });

  it("dismisses all, shows the empty state and closes on outside click", async () => {
    can.mockImplementation((p) => p === "VIEW_STOCK");
    api.inventory.mockResolvedValue(inventory);
    renderBell();
    await screen.findByTestId("alerts-badge");
    fireEvent.click(screen.getByRole("button", { name: /Alerts/ }));
    fireEvent.click(screen.getByRole("button", { name: "Dismiss all" }));
    expect(screen.getByText("All clear")).toBeInTheDocument();
    expect(screen.queryByTestId("alerts-badge")).toBeNull();

    fireEvent.mouseDown(screen.getByText("outside"));
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("renders nothing without any alert permission", () => {
    can.mockReturnValue(false);
    const { container } = renderBell();
    expect(container.querySelector("button")).toBeNull();
  });
});
