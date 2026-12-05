import { describe, expect, it } from "vitest";
import { en } from "../locales/en";
import { ar } from "../locales/ar";
import { fr } from "../locales/fr";
import { zh } from "../locales/zh";
import { translate } from "./i18n";

describe("i18n", () => {
  it("fills placeholders", () => {
    expect(translate("dashboard.invoicesIssued", { count: 3 }, "en")).toBe("3 invoices issued");
    expect(translate("guard.text", { permission: "VIEW_STOCK" }, "ar")).toContain("VIEW_STOCK");
  });

  it("keeps the same placeholders in every language", () => {
    const placeholders = (text: string) => (text.match(/\{\w+\}/g) ?? []).sort().join(",");
    for (const dictionary of [fr, ar, zh]) {
      for (const key of Object.keys(en) as (keyof typeof en)[]) {
        expect(placeholders(dictionary[key]), key).toBe(placeholders(en[key]));
      }
    }
  });
});
