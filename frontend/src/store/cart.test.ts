import { describe, expect, it } from "vitest";
import type { ProductCard } from "../api";
import { type CartItem, cartTotals, priceWithTax, checkoutLines, colorToAdd, itemCount, itemOf, MAX_LINES, MAX_QTY, repriced, withItem, withoutItem, withQty } from "./cart";

const card: ProductCard = {
  id: "PRD-0001",
  name: "Casaco de Lã Alder",
  description: "",
  category: "outerwear",
  image: "wool-coat",
  attributes: {},
  colors: ["red", "navy"],
  sizes: ["S", "M"],
  price: 60,
  currency: "BRL",
  rating: { average: null, count: 0 },
  units: 7,
  units_by_variant: { "red/M": 0, "navy/M": 2, "red/S": 5 },
  score: null,
  low_stock: false,
};
const navyM = itemOf(card, "navy", "M");

describe("cart lines", () => {
  it("adds the first color that has the size", () => {
    expect(colorToAdd(card, "M")).toBe("navy");
    expect(navyM.units).toBe(2);
  });
  it("merges the same variant and never goes past the units in the region", () => {
    let cart = withItem([], navyM);
    cart = withItem(cart, navyM);
    cart = withItem(cart, navyM);
    expect(cart).toHaveLength(1);
    expect(cart[0].qty).toBe(2);
  });
  it("keeps quantities between 1 and the cart limit", () => {
    const plenty: CartItem = { ...itemOf(card, "red", "S"), units: 50 };
    expect(withQty([plenty], plenty, 9)[0].qty).toBe(MAX_QTY);
    expect(withQty([plenty], plenty, 0)[0].qty).toBe(1);
  });
  it("holds at most the line limit and removes a line", () => {
    let cart: CartItem[] = [];
    for (let n = 0; n <= MAX_LINES; n++) cart = withItem(cart, { ...navyM, productId: `PRD-${n}` });
    expect(cart).toHaveLength(MAX_LINES);
    expect(withoutItem(cart, cart[0])).toHaveLength(MAX_LINES - 1);
  });
});

describe("cart totals", () => {
  it("charges shipping below the threshold and 10% tax, like the server", () => {
    const cart = [{ ...navyM, qty: 1 }];
    expect(cartTotals(cart)).toEqual({ subtotal: 60, shipping: 37.9, tax: 6, total: 103.9 });
  });
  it("ships for free from the threshold of the cart's currency", () => {
    const cart = [{ ...navyM, qty: 2 }];
    expect(cartTotals(cart)).toEqual({ subtotal: 120, shipping: 37.9, tax: 12, total: 169.9 });
    expect(cartTotals([{ ...navyM, currency: "USD", qty: 2 }])).toEqual({ subtotal: 120, shipping: 0, tax: 12, total: 132 });
    expect(itemCount(cart)).toBe(2);
  });
  it("charges nothing when every line sold out", () => {
    expect(cartTotals([])).toEqual({ subtotal: 0, shipping: 0, tax: 0, total: 0 });
  });
  it("sends product, color, size and quantity to the checkout", () => {
    expect(checkoutLines([{ ...navyM, qty: 2 }])).toEqual([{ product_id: "PRD-0001", color: "navy", size: "M", qty: 2 }]);
  });
});

describe("price with tax", () => {
  it("is what a one-item order totals when shipping is free, like the confirmation shows", () => {
    expect(priceWithTax(612.19)).toBe(673.41);
    expect(cartTotals([{ ...navyM, price: 612.19, qty: 1 }]).total).toBe(priceWithTax(612.19));
  });
});

describe("a cart kept across a sign-in", () => {
  const usCard: ProductCard = { ...card, price: 12.99, currency: "USD", units_by_variant: { "navy/M": 1 } };
  it("takes the new shopper's price and currency, keeping color and size", () => {
    const line = repriced({ ...itemOf(usCard, "navy", "M"), qty: 1 }, card);
    expect([line.price, line.currency, line.color, line.size]).toEqual([60, "BRL", "navy", "M"]);
  });
  it("keeps the quantity within the units of the new region", () => {
    const line = repriced({ ...navyM, units: 5, qty: 3 }, usCard);
    expect(line.qty).toBe(1);
  });
});
