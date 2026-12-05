import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import RequirePermission from "./RequirePermission";
import { LanguageProvider } from "../lib/i18n";

const can = vi.fn<(permission?: string) => boolean>();
vi.mock("../features/auth/AuthContext", () => ({ useAuth: () => ({ can }) }));

function renderGuard() {
  return render(
    <LanguageProvider>
      <MemoryRouter>
        <RequirePermission permission="VIEW_AUDIT_LOGS">
          <p>secret page</p>
        </RequirePermission>
      </MemoryRouter>
    </LanguageProvider>,
  );
}

describe("RequirePermission", () => {
  it("renders the page when allowed", () => {
    can.mockReturnValue(true);
    renderGuard();
    expect(screen.getByText("secret page")).toBeInTheDocument();
  });

  it("shows the missing permission otherwise", () => {
    can.mockReturnValue(false);
    renderGuard();
    expect(screen.queryByText("secret page")).not.toBeInTheDocument();
    expect(screen.getByText(/VIEW_AUDIT_LOGS/)).toBeInTheDocument();
  });
});
