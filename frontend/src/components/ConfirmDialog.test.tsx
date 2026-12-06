import { describe, expect, it } from "vitest";
import { act, fireEvent, render, screen } from "@testing-library/react";
import { LanguageProvider } from "../lib/i18n";
import { ConfirmProvider, useConfirm } from "./ConfirmDialog";

function Harness({ onResult }: { onResult: (value: boolean) => void }) {
  const confirm = useConfirm();
  return (
    <button type="button" onClick={() => void confirm({ message: "Archive it?", danger: true }).then(onResult)}>
      open
    </button>
  );
}

function setup() {
  const results: boolean[] = [];
  render(
    <LanguageProvider>
      <ConfirmProvider>
        <Harness onResult={(value) => results.push(value)} />
      </ConfirmProvider>
    </LanguageProvider>,
  );
  fireEvent.click(screen.getByText("open"));
  return results;
}

describe("ConfirmDialog", () => {
  it("resolves true when confirmed", async () => {
    const results = setup();
    expect(screen.getByRole("alertdialog")).toHaveTextContent("Archive it?");
    await act(async () => fireEvent.click(screen.getByText("Confirm")));
    expect(results).toEqual([true]);
    expect(screen.queryByRole("alertdialog")).toBeNull();
  });

  it("resolves false on cancel and on Escape", async () => {
    const results = setup();
    await act(async () => fireEvent.click(screen.getByText("Cancel")));
    fireEvent.click(screen.getByText("open"));
    await act(async () => fireEvent.keyDown(window, { key: "Escape" }));
    expect(results).toEqual([false, false]);
  });
});
