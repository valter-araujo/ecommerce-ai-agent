import { describe, expect, it } from "vitest";
import type { LiveEvent } from "./api";
import { cityOf, formatMoney, latestStockOf, withEvent } from "./liveFeed";

const order: LiveEvent = { kind: "order_placed", committed_at: null, atlas_to_api_ms: 40, order_id: "ORD-512345" };
const stock: LiveEvent = { kind: "stock", committed_at: null, atlas_to_api_ms: 41, available: 1, before: 2 };

describe("live feed", () => {
  it("keeps the newest event first and at most 20", () => {
    let events: LiveEvent[] = [];
    for (let n = 0; n < 25; n++) events = withEvent(events, { ...order, order_id: `ORD-${n}` });
    expect(events).toHaveLength(20);
    expect(events[0].order_id).toBe("ORD-24");
  });
  it("shows the most recent stock change", () => {
    expect(latestStockOf([order, stock, { ...stock, available: 2 }])?.available).toBe(1);
    expect(latestStockOf([order])).toBeNull();
  });
  it("names the warehouse city and formats money in the screen language", () => {
    expect(cityOf("WH-LATAM-SAO")).toBe("São Paulo");
    expect(formatMoney(233.41, "BRL", "pt-BR")).toContain("233,41");
  });
});
