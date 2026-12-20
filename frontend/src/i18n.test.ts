import { describe, expect, it } from "vitest";
import { customerLocale, DEFAULT_LOCALE, VISITOR_LOCALE, LOCALES, MESSAGES } from "./i18n";

// Product names read the same in every language.
const SAME_IN_EVERY_LANGUAGE = new Set(["graphMongo"]);

// Functions are compared by what they render with sample arguments.
function rendered(value: unknown): unknown {
  return typeof value === "function" ? value("Ana", 3) : value;
}

describe("i18n", () => {
  it("offers the same keys in every language", () => {
    const keys = Object.keys(MESSAGES.en).sort();
    expect(Object.keys(MESSAGES["pt-BR"]).sort()).toEqual(keys);
    expect(Object.keys(MESSAGES.es).sort()).toEqual(keys);
  });
  it("translates every text: nothing falls back to English", () => {
    for (const locale of ["pt-BR", "es"] as const) {
      const untranslated = Object.keys(MESSAGES.en).filter(
        (key) =>
          !SAME_IN_EVERY_LANGUAGE.has(key) &&
          rendered(MESSAGES[locale][key as keyof typeof MESSAGES.en]) ===
          rendered(MESSAGES.en[key as keyof typeof MESSAGES.en]),
      );
      expect(untranslated, locale).toEqual([]);
    }
  });
  it("puts Brazilian Portuguese first and as the default", () => {
    expect(LOCALES[0]).toBe("pt-BR");
    expect(DEFAULT_LOCALE).toBe("pt-BR");
  });
});

describe("customerLocale", () => {
  it("speaks the customer's language in each demo country", () => {
    expect(customerLocale("ES")).toBe("es");
    expect(customerLocale("MX")).toBe("es");
    expect(customerLocale("BR")).toBe("pt-BR");
    expect(customerLocale("US")).toBe("en");
    expect(customerLocale("SG")).toBe("en");
  });

  it("opens an anonymous visitor in English", () => {
    expect(VISITOR_LOCALE).toBe("en");
  });

  it("keeps the screen's choice for an unknown country", () => {
    expect(customerLocale(null)).toBeNull();
    expect(customerLocale("FR")).toBeNull();
  });
});
