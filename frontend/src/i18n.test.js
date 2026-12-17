import { describe, expect, it } from "vitest";
import { DEFAULT_LOCALE, LOCALES, MESSAGES } from "./i18n";
// Functions are compared by what they render with sample arguments.
function rendered(value) {
    return typeof value === "function" ? value("Ana", 3) : value;
}
describe("i18n", () => {
    it("offers the same keys in every language", () => {
        const keys = Object.keys(MESSAGES.en).sort();
        expect(Object.keys(MESSAGES["pt-BR"]).sort()).toEqual(keys);
        expect(Object.keys(MESSAGES.es).sort()).toEqual(keys);
    });
    it("translates every text: nothing falls back to English", () => {
        for (const locale of ["pt-BR", "es"]) {
            const untranslated = Object.keys(MESSAGES.en).filter((key) => rendered(MESSAGES[locale][key]) ===
                rendered(MESSAGES.en[key]));
            expect(untranslated, locale).toEqual([]);
        }
    });
    it("puts Brazilian Portuguese first and as the default", () => {
        expect(LOCALES[0]).toBe("pt-BR");
        expect(DEFAULT_LOCALE).toBe("pt-BR");
    });
});
