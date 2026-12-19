// The cart preview charges what the server's order will charge: same golden numbers as backend/tests/test_pricing.py.
import { describe, expect, it } from "vitest";
import { type CartItem, cartTotals, priceWithTax } from "./cart";
import catalog from "./pricing.catalog.json";
import golden from "./pricing.golden.json";
import { SHIPPING, TAX_RATE } from "./pricing";
import { INSTALLMENTS, installment, trustLines } from "./storeLogic";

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

// Every product of the store in every currency (pricing.catalog.json, from backend/scripts/price_catalog.py).
describe("every product, every currency: tax, installments and the order", () => {
  const toCents = (value: number) => Math.round(value * 100);
  it("covers the whole catalog", () => {
    expect(new Set(catalog.rows.map((row) => row.productId)).size).toBe(50);
    expect(new Set(catalog.rows.map((row) => row.currency))).toEqual(new Set(Object.keys(SHIPPING)));
  });
  for (const row of catalog.rows) {
    it(`${row.productId} in ${row.currency}`, () => {
      expect(priceWithTax(row.price)).toBe(row.priceWithTax);
      const totals = cartTotals(cartOf(row.price, row.currency, 1));
      expect({ subtotal: totals.subtotal, shipping: totals.shipping, tax: totals.tax, total: totals.total }).toEqual(row.order);
      for (const amount of [row.priceWithTax, row.order.total]) {
        const each = toCents(installment(amount));
        expect(each).toBe(Math.round(toCents(amount) / INSTALLMENTS)); // the nearest cent, never cut down
        expect(Math.abs(each * INSTALLMENTS - toCents(amount))).toBeLessThanOrEqual(3); // six of them ≈ the total
      }
    });
  }
});
