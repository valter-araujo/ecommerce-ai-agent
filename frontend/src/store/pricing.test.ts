// The cart preview charges what the server's order will charge: same golden numbers as backend/tests/test_pricing.py.
import { describe, expect, it } from "vitest";
import { type CartItem, cartTotals } from "./cart";
import golden from "./pricing.golden.json";
import { SHIPPING, TAX_RATE } from "./pricing";
import { trustLines } from "./storeLogic";

function cartOf(price: number, currency: string, qty: number): CartItem[] {
  return [{ productId: "PRD", name: "", image: "", color: "navy", size: "M", price, currency, units: 5, qty }];
}

describe("pricing mirrors backend/copilot/pricing.py", () => {
  it("has the same tax and shipping rules", () => {
    expect(TAX_RATE).toBe(golden.taxRate);
    expect(SHIPPING).toEqual(golden.shipping);
  });

  for (const c of golden.cases) {
    it(`cart of ${c.productId} in ${c.currency} totals like the order`, () => {
      expect(cartTotals(cartOf(c.price, c.currency, 1))).toEqual(c.cart["1"]);
      expect(cartTotals(cartOf(c.price, c.currency, 2))).toEqual(c.cart["2"]);
    });
  }

  it("shows the free shipping threshold of the shopper's currency", () => {
    const s = { trust: (from: string) => [from] };
    expect(trustLines(s, "LATAM", "pt-BR")[0]).toBe("R$\u00a0500,00");
    expect(trustLines(s, "APAC", "en")[0]).toBe("SGD\u00a0130.00");
  });
});
