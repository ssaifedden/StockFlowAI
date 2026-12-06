import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import StatusBadge, { toneForStatus } from "./StatusBadge";

describe("StatusBadge", () => {
  it("picks one colour per business status", () => {
    expect(toneForStatus("PAID")).toBe("success");
    expect(toneForStatus("DRAFT")).toBe("warning");
    expect(toneForStatus("UNMATCHED")).toBe("danger");
    expect(toneForStatus("SOMETHING_NEW")).toBe("neutral");
  });

  it("lets an explicit tone win over the status", () => {
    render(
      <StatusBadge status="PAID" tone="danger">
        Paid
      </StatusBadge>,
    );
    expect(screen.getByText("Paid").className).toContain("bg-rose-50");
  });
});
