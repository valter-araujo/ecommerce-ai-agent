import { describe, expect, it } from "vitest";
import { foundBy, fusionFormula, rankBar } from "./whyResult";

describe("why this result", () => {
  it("says which searches found the product", () => {
    expect(foundBy({ words: 1, meaning: 2 })).toBe("both");
    expect(foundBy({ words: null, meaning: 1 })).toBe("meaning");
    expect(foundBy({ words: 3, meaning: null })).toBe("words");
  });

  it("writes the reciprocal rank fusion score with the ranks that count", () => {
    expect(fusionFormula({ words: 1, meaning: 2 }, "pt-BR")).toBe("1/(60+1) + 1/(60+2) = 0,0325");
    expect(fusionFormula({ words: null, meaning: 1 }, "en")).toBe("1/(60+1) = 0.0164");
  });

  it("fills the bar by rank and leaves it empty when not found", () => {
    expect(rankBar(1, 9)).toBe(1);
    expect(rankBar(null, 9)).toBe(0);
    expect(rankBar(20, 20)).toBeGreaterThan(0);
  });
});
