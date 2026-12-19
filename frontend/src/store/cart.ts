// The cart's decisions without React: lines, quantities, totals and what the checkout sends.
import type { CheckoutLine, ProductCard } from "../api";
import { shippingRule, TAX_RATE } from "./pricing";
import { unitsOfSize } from "./storeLogic";

/** Mirrors backend/copilot/cart.py: the limits of one cart. */
export const MAX_LINES = 6;
export const MAX_QTY = 3;

export interface CartItem {
  productId: string;
  name: string;
  image: string;
  color: string;
  size: string;
  price: number;
  currency: string;
  units: number; // units of this color and size in the shopper's region when it was added
  qty: number;
}

export function sameVariant(a: Pick<CartItem, "productId" | "color" | "size">, b: Pick<CartItem, "productId" | "color" | "size">) {
  return a.productId === b.productId && a.color === b.color && a.size === b.size;
}

/** The color the grid's button adds: the first with units of that size. */
export function colorToAdd(card: ProductCard, size: string): string {
  return card.colors.find((color) => unitsOfSize(card, size, color) > 0) ?? card.colors[0];
}

export function itemOf(card: ProductCard, color: string, size: string): CartItem {
  return {
    productId: card.id,
    name: card.name,
    image: card.image,
    color,
    size,
    price: card.price,
    currency: card.currency,
    units: unitsOfSize(card, size, color),
    qty: 1,
  };
}

/** Adds one unit, merging the same variant. Returns the cart as it was when a limit is reached. */
export function withItem(cart: CartItem[], item: CartItem): CartItem[] {
  const existing = cart.find((line) => sameVariant(line, item));
  if (existing) return withQty(cart, existing, existing.qty + 1);
  return cart.length >= MAX_LINES ? cart : [...cart, item];
}

/** Sets the quantity between 1 and the cart limit (and the units in the region). */
export function withQty(cart: CartItem[], item: CartItem, qty: number): CartItem[] {
  const ceiling = Math.min(MAX_QTY, Math.max(item.units, 1));
  const clamped = Math.min(Math.max(qty, 1), ceiling);
  return cart.map((line) => (sameVariant(line, item) ? { ...line, qty: clamped } : line));
}

export function withoutItem(cart: CartItem[], item: Pick<CartItem, "productId" | "color" | "size">): CartItem[] {
  return cart.filter((line) => !sameVariant(line, item));
}

/** The same line priced for the shopper's region now: a cart kept across a sign-in keeps its sizes and quantities. */
export function repriced(line: CartItem, card: ProductCard): CartItem {
  const item = { ...itemOf(card, line.color, line.size), qty: line.qty };
  return { ...item, qty: Math.min(item.qty, MAX_QTY, Math.max(item.units, 1)) };
}

export function itemCount(cart: CartItem[]): number {
  return cart.reduce((sum, line) => sum + line.qty, 0);
}

export interface CartTotals {
  subtotal: number;
  shipping: number;
  tax: number;
  total: number;
}

const cents = (value: number) => Math.round(value * 100) / 100;

/** The same rule as the order the server writes: shipping free from the currency's threshold, 10% tax. */
export function cartTotals(cart: CartItem[]): CartTotals {
  const subtotal = cents(cart.reduce((sum, line) => sum + line.price * line.qty, 0));
  const rule = shippingRule(cart[0]?.currency ?? "USD");
  const shipping = subtotal === 0 || subtotal >= rule.freeFrom ? 0 : rule.fee; // nothing to ship, nothing to charge
  const tax = taxOf(subtotal);
  return { subtotal, shipping, tax, total: cents(subtotal + shipping + tax) };
}

/** One unit with its 10% tax, as the order will charge it: what the 6 installments of a product page divide. */
export function priceWithTax(price: number): number {
  return cents(price + taxOf(price));
}

/** 10% of the subtotal, rounded to cents: the server's rule (copilot/pricing.py order_totals). */
function taxOf(subtotal: number): number {
  return cents(subtotal * TAX_RATE);
}

export function checkoutLines(cart: CartItem[]): CheckoutLine[] {
  return cart.map((line) => ({ product_id: line.productId, color: line.color, size: line.size, qty: line.qty }));
}

/** The cart survives a reload of the page, per session. */
export function savedCart(sessionId: string): CartItem[] {
  try {
    const saved = JSON.parse(localStorage.getItem(cartKey(sessionId)) ?? "[]");
    return Array.isArray(saved) ? saved : [];
  } catch {
    return [];
  }
}

export function saveCart(sessionId: string, cart: CartItem[]): void {
  localStorage.setItem(cartKey(sessionId), JSON.stringify(cart));
}

const cartKey = (sessionId: string) => `store.cart.${sessionId}`;
