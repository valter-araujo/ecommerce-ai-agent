import { describe, expect, it } from "vitest";
import { visitorId } from "./visitor";

function memoryStorage(initial: Record<string, string> = {}) {
  const values = new Map(Object.entries(initial));
  return {
    getItem: (key: string) => values.get(key) ?? null,
    setItem: (key: string, value: string) => void values.set(key, value),
  };
}

describe("visitorId", () => {
  it("creates an id once and keeps it across reloads", () => {
    const storage = memoryStorage();
    const first = visitorId(storage);
    expect(first).toMatch(/^[0-9a-f]{32}$/);
    expect(visitorId(storage)).toBe(first);
  });
  it("replaces a stored value the API would refuse", () => {
    const storage = memoryStorage({ "copilot.visitor": "../../x" });
    expect(visitorId(storage, () => "fresh-visitor-01")).toBe("fresh-visitor-01");
  });
});
