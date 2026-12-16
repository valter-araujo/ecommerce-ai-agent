import { describe, expect, it } from "vitest";
import { LOCALES } from "./i18n";
import { rawStory, STORY_CUSTOMERS, STORY_LOCALES, storyFor } from "./demoStories";

describe("demo stories", () => {
  it("tell every customer's story in every language", () => {
    expect([...STORY_LOCALES].sort()).toEqual([...LOCALES].sort());
    for (const locale of LOCALES) {
      for (const customer of STORY_CUSTOMERS) expect(rawStory(customer, locale), `${customer} ${locale}`).toBeDefined();
    }
  });
  it("puts the customer's own question first on the phone, then the shared ones", () => {
    const story = storyFor("CUS-0020", "pt-BR");
    expect(story?.order).toBe("ORD-100006");
    expect(story?.customerSuggestions.map((s) => s.text)).toEqual([
      "Minha jaqueta chega antes do Natal?",
      "Me avise pelo WhatsApp",
      "Quais formas de pagamento posso usar?",
    ]);
    expect(story?.agentSuggestions).toHaveLength(3);
  });
  it("has no story for an unknown customer", () => {
    expect(storyFor("CUS-9999", "en")).toBeNull();
  });
});
