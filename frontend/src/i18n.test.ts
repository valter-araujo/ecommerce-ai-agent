import { describe, expect, it } from "vitest";
import { MESSAGES, initialLocale } from "./i18n";

describe("i18n", () => {
  it("offers the same keys in every language", () => {
    const keys = Object.keys(MESSAGES.en).sort();
    expect(Object.keys(MESSAGES["pt-BR"]).sort()).toEqual(keys);
    expect(Object.keys(MESSAGES.es).sort()).toEqual(keys);
  });
  it("starts in the browser language when offered", () => {
    expect(initialLocale(["pt-PT", "en"])).toBe("pt-BR");
    expect(initialLocale(["fr-FR"])).toBe("en");
  });
});
