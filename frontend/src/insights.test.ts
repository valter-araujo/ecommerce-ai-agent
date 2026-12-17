import { describe, expect, it } from "vitest";
import { atlasUrl, brtClock, isStale, STALE_MS } from "./insights";

describe("insights", () => {
  it("links each tab to its own dashboard in Atlas Charts", () => {
    expect(atlasUrl("store")).toMatch(/\/dashboards\/73619c2d-/);
    expect(atlasUrl("agent")).toMatch(/\/dashboards\/e19050c6-/);
  });
  it("calls the data stale before the first refresh and after two missed ones", () => {
    expect(isStale(null, 0)).toBe(true);
    expect(isStale(1_000, 1_000 + STALE_MS)).toBe(false);
    expect(isStale(1_000, 1_001 + STALE_MS)).toBe(true);
  });
  it("shows the time in Brasília, three hours behind UTC", () => {
    expect(brtClock(Date.UTC(2026, 11, 17, 17, 58))).toBe("14:58");
  });
});
