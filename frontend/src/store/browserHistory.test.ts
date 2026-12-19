import { describe, expect, it } from "vitest";
import { historyStep } from "./browserHistory";

const home = { page: "shop", open: null as string | null, typed: "", cartOpen: false };

describe("history step", () => {
  it("rewrites the entry the store starts on", () => {
    expect(historyStep(undefined, home)).toBe("replace");
  });

  it("adds an entry for a new screen", () => {
    expect(historyStep(home, { ...home, open: "P-1" })).toBe("push");
    expect(historyStep(home, { ...home, typed: "casaco" })).toBe("push");
  });

  it("keeps one entry while the same search is typed", () => {
    expect(historyStep({ ...home, typed: "casa" }, { ...home, typed: "casaco" })).toBe("replace");
  });

  it("does nothing on the screen the history already shows (back and forward)", () => {
    expect(historyStep({ ...home, open: "P-1" }, { ...home, open: "P-1" })).toBe("none");
  });

  it("steps back when the cart the last entry opened is closed, so back does not open it again", () => {
    expect(historyStep({ ...home, cartOpen: true }, home)).toBe("back");
    expect(historyStep({ ...home, cartOpen: true }, { ...home, open: "P-1" })).toBe("push");
  });
});
