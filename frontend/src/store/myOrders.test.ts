import { describe, expect, it } from "vitest";
import type { MyOrder } from "../api";
import { inPeriod, returnUntil, shownOrders, stepIndex } from "./myOrders";

const order = (id: string, status: string, placed: string, delivered: string | null = null): MyOrder => ({
  id,
  placed_at: placed,
  status,
  total: 10,
  currency: "BRL",
  items: [{ product_id: "P", name: "Camisa de Linho Isle", image: "shirt", color: "navy", size: "S", qty: 1 }],
  shipment: { carrier: "Andes Express", tracking: "TRK1", status: "x", eta: null, delivered_at: delivered },
  history: [],
});
const NOW = new Date("2026-12-18T12:00:00Z");
const shipped = order("ORD-1", "shipped", "2026-12-15T12:00:00Z");
const delivered = order("ORD-2", "delivered", "2026-12-01T12:00:00Z", "2026-12-05T12:00:00Z");
const old = order("ORD-3", "delivered", "2026-01-10T12:00:00Z", "2026-01-12T12:00:00Z");

describe("my orders", () => {
  it("places each status on the four delivery steps", () => {
    expect(stepIndex("placed")).toBe(0);
    expect(stepIndex("shipped")).toBe(2);
    expect(stepIndex("cancelled")).toBe(-1);
  });
  it("filters by tab, period and words", () => {
    const all = [shipped, delivered, old];
    expect(shownOrders(all, "on_the_way", 0, "", NOW)).toEqual([shipped]);
    expect(shownOrders(all, "delivered", 3, "", NOW)).toEqual([delivered]);
    expect(shownOrders(all, "all", 0, "ord-3", NOW)).toEqual([old]);
    expect(shownOrders(all, "all", 0, "linho", NOW)).toHaveLength(3);
    expect(inPeriod(old, 12, NOW)).toBe(true);
  });
  it("gives 30 days of free returns from the delivery, only once delivered", () => {
    expect(returnUntil(delivered)?.toISOString()).toBe("2027-01-04T12:00:00.000Z");
    expect(returnUntil(shipped)).toBeNull();
  });
});
