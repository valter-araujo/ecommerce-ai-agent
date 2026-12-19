// The store's decisions without React: filters, chips, stock lines and the size to add.
import type { ProductCard, StoreFilters } from "../api";
import type { Locale } from "../i18n";
import { formatMoney } from "../liveFeed";
import { currencyOf, shippingRule } from "./pricing";
import type { StoreText } from "./storeText";

export const EMPTY_FILTERS: StoreFilters = {
  category: [],
  color: [],
  size: [],
  material: [],
  waterproof: null,
  in_stock: false, // sold-out products stay, at the end, with «Avise-me»
};
export type ListFilter = "category" | "color" | "size" | "material";

/** Tick or untick one value of a list filter. */
export function toggled(filters: StoreFilters, key: ListFilter, value: string): StoreFilters {
  const list = filters[key];
  return { ...filters, [key]: list.includes(value) ? list.filter((v) => v !== value) : [...list, value] };
}

export interface Chip {
  key: ListFilter | "waterproof";
  value: string;
}

/** The ticked filters, one chip each, in the order of the filter panel. */
export function activeChips(filters: StoreFilters): Chip[] {
  const chips: Chip[] = [];
  for (const key of ["category", "waterproof", "color", "size", "material"] as const) {
    if (key === "waterproof") {
      if (filters.waterproof !== null) chips.push({ key, value: String(filters.waterproof) });
    } else {
      for (const value of filters[key]) chips.push({ key, value });
    }
  }
  return chips;
}

export function withoutChip(filters: StoreFilters, chip: Chip): StoreFilters {
  return chip.key === "waterproof" ? { ...filters, waterproof: null } : toggled(filters, chip.key, chip.value);
}

export function clearedFilters(filters: StoreFilters): StoreFilters {
  return { ...EMPTY_FILTERS, in_stock: filters.in_stock };
}

/**
 * The size the card's button adds: the one ticked in the filters, else the shopper's own (Mira's memory),
 * else the only one. Null: the shopper must choose.
 */
export function sizeToAdd(card: ProductCard, filters: StoreFilters, mine: string | null = null): string | null {
  const ticked = card.sizes.find((size) => filters.size.includes(size));
  if (ticked) return ticked;
  if (mine && card.sizes.includes(mine) && unitsOfSize(card, mine) > 0) return mine;
  return card.sizes.length === 1 ? card.sizes[0] : null;
}

/** The shopper's remembered size for this kind of product: shoe size for footwear, clothing size otherwise. */
export function mySize(card: ProductCard, sizes: { clothing: string | null; shoe: string | null }): string | null {
  return card.category === "footwear" ? sizes.shoe : sizes.clothing;
}

export function unitsOfSize(card: ProductCard, size: string, color?: string): number {
  return Object.entries(card.units_by_variant)
    .filter(([key]) => {
      const [variantColor, variantSize] = key.split("/");
      return variantSize === size && (!color || variantColor === color);
    })
    .reduce((sum, [, units]) => sum + units, 0);
}

export type StockLevel = "out" | "low" | "ok";
export const LOW_STOCK = 3;

export function stockLevel(units: number): StockLevel {
  if (units <= 0) return "out";
  return units <= LOW_STOCK ? "low" : "ok";
}

export const INSTALLMENTS = 6;

/** One sixth of the price, rounded to the nearest cent (R$ 612,59 → 6 × R$ 102,10); the last one takes the cent left. */
export function installment(price: number): number {
  return Math.round(Math.round(price * 100) / INSTALLMENTS) / 100;
}

/** Star icons for a rating: full, half or empty, five of them. */
export function stars(average: number | null): ("full" | "half" | "empty")[] {
  const value = average ?? 0;
  return [1, 2, 3, 4, 5].map((n) => (value >= n ? "full" : value >= n - 0.5 ? "half" : "empty"));
}

const LETTER_SIZES = ["ONE", "S", "M", "L", "XL"];

/** Letters in wear order, then numbers ascending. */
export function sizeOrder(size: string): number {
  const letter = LETTER_SIZES.indexOf(size);
  return letter >= 0 ? letter : 100 + Number(size);
}

/** How a size reads on screen: the catalog's "ONE" becomes the locale's "one size". */
export function sizeLabel(size: string, s: Pick<StoreText, "oneSize">): string {
  return size === "ONE" ? s.oneSize : size;
}

/** The trust strip in the shopper's currency: "Free shipping over R$ 500,00", returns, installments, secure checkout. */
export function trustLines(s: Pick<StoreText, "trust">, region: string, locale: Locale): string[] {
  const currency = currencyOf(region);
  return s.trust(formatMoney(shippingRule(currency).freeFrom, currency, locale));
}

/** Sizes in two rows, letters (clothes) then numbers (trousers and shoes); an empty row is left out. */
export function sizeRows(sizes: string[]): string[][] {
  const isNumber = (size: string) => !Number.isNaN(Number(size));
  return [sizes.filter((size) => !isNumber(size)), sizes.filter(isNumber)].filter((row) => row.length > 0);
}

/** The window keeps sold-out products, after the ones in stock, in the search's order. */
export function soldOutLast(cards: ProductCard[]): { inStock: ProductCard[]; soldOut: ProductCard[] } {
  return { inStock: cards.filter((card) => card.units > 0), soldOut: cards.filter((card) => card.units <= 0) };
}

/** What the menu narrows on the screen, beyond the search filters: one product type, or only the sold-out shelf. */
export interface MenuNarrowing {
  type: string | null;
  soldOutOnly: boolean;
}
export const NO_NARROWING: MenuNarrowing = { type: null, soldOutOnly: false };

/** The cards the menu leaves on screen. The type is the product's picture (wool-coat, puffer…), as in the catalog. */
export function narrowed(cards: ProductCard[], narrowing: MenuNarrowing): ProductCard[] {
  return cards.filter(
    (card) => (narrowing.type === null || card.image === narrowing.type) && (!narrowing.soldOutOnly || card.units <= 0),
  );
}
