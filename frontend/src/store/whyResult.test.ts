import { describe, expect, it } from "vitest";
import type { ProductCard } from "../api";
import { flatSearch, foundBy, fusionFormula, movesBetween, noteBar, rankBar, scoreFormula, whyOf } from "./whyResult";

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

  it("writes the $scoreFusion average, a search that did not find the product counting 0", () => {
    expect(scoreFormula({ words: 0.94, meaning: 0.66 }, "pt-BR")).toBe("(0,940 + 0,660) / 2 = 0,800");
    expect(scoreFormula({ words: null, meaning: 0.66 }, "en")).toBe("(0.000 + 0.660) / 2 = 0.330");
    expect(noteBar(0.94)).toBe(0.94);
    expect(noteBar(null)).toBe(0);
  });

  const card = (id: string, extra: Partial<ProductCard> = {}) => ({ id, ...extra }) as ProductCard;

  it("reads ranks or scores by how the list was merged", () => {
    const both = card("a", { ranks: { words: 1, meaning: 2 }, notes: null });
    expect(whyOf(both, "rank")).toEqual({ words: 1, meaning: 2 });
    expect(whyOf(both, "score")).toBeNull();
  });

  it("finds the search whose scores barely change, where the other one decides", () => {
    const flat = [card("a", { notes: { words: 0.98, meaning: 0.68 } }), card("b", { notes: { words: 0.72, meaning: 0.66 } })];
    expect(flatSearch(flat)).toBe("meaning");
    expect(flatSearch([card("a", { notes: { words: 0.98, meaning: 0.9 } }), card("b", { notes: { words: 0.5, meaning: 0.4 } })])).toBeNull();
  });

  it("counts how many places each product moved after a switch", () => {
    expect(movesBetween([card("a"), card("b"), card("c")], [card("c"), card("a"), card("b")])).toEqual({ c: 2, a: -1, b: -1 });
  });
});
