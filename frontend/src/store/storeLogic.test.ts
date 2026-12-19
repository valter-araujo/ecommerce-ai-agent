import { describe, expect, it } from "vitest";
import { type ProductCard, searchQuery } from "../api";
import {
  activeChips,
  clearedFilters,
  EMPTY_FILTERS,
  installment,
  narrowed,
  NO_NARROWING,
  sizeLabel,
  sizeOrder,
  sizeRows,
  sizeToAdd,
  soldOutLast,
  stars,
  stockLevel,
  toggled,
  unitsOfSize,
  withoutChip,
} from "./storeLogic";

const card: ProductCard = {
  id: "PRD-0001",
  name: "Alder Wool Coat",
  description: "",
  category: "Outerwear",
  image: "wool-coat",
  attributes: { material: "Wool blend" },
  colors: ["red", "navy"],
  sizes: ["S", "M", "L"],
  price: 212.19,
  currency: "BRL",
  rating: { average: 4, count: 7 },
  units: 9,
  units_by_variant: { "red/S": 0, "navy/S": 0, "red/M": 4, "navy/M": 2, "red/L": 3 },
  score: null,
  low_stock: false,
};

describe("store filters", () => {
  it("ticks and unticks a value", () => {
    const once = toggled(EMPTY_FILTERS, "color", "red");
    expect(once.color).toEqual(["red"]);
    expect(toggled(once, "color", "red").color).toEqual([]);
  });
  it("lists one chip per active filter and removes each", () => {
    const filters = { ...toggled(EMPTY_FILTERS, "size", "M"), waterproof: true };
    const chips = activeChips(filters);
    expect(chips).toEqual([
      { key: "waterproof", value: "true" },
      { key: "size", value: "M" },
    ]);
    expect(withoutChip(filters, chips[0]).waterproof).toBeNull();
    expect(withoutChip(filters, chips[1]).size).toEqual([]);
  });
  it("clears everything but the in-stock switch", () => {
    const filters = { ...toggled(EMPTY_FILTERS, "category", "Outerwear"), in_stock: false };
    expect(clearedFilters(filters)).toEqual({ ...EMPTY_FILTERS, in_stock: false });
  });
});

describe("sizes and stock", () => {
  it("adds the ticked size or the only one, else asks the shopper to choose", () => {
    expect(sizeToAdd(card, toggled(EMPTY_FILTERS, "size", "L"))).toBe("L");
    expect(sizeToAdd({ ...card, sizes: ["ONE"] }, EMPTY_FILTERS)).toBe("ONE");
    expect(sizeToAdd(card, EMPTY_FILTERS)).toBeNull();
  });
  it("splits sizes into letters and numbers", () => {
    expect(sizeRows(["S", "M", "28", "30"])).toEqual([["S", "M"], ["28", "30"]]);
    expect(sizeRows(["38"])).toEqual([["38"]]);
  });
  it("sums units of a size, for one color or all", () => {
    expect(unitsOfSize(card, "M")).toBe(6);
    expect(unitsOfSize(card, "M", "navy")).toBe(2);
    expect(unitsOfSize(card, "S")).toBe(0);
  });
  it("calls three units or fewer low stock", () => {
    expect([0, 3, 4].map(stockLevel)).toEqual(["out", "low", "ok"]);
  });
  it("orders letter sizes by wear, then numbers", () => {
    expect(["32", "L", "28", "ONE", "S"].sort((a, b) => sizeOrder(a) - sizeOrder(b))).toEqual(["ONE", "S", "L", "28", "32"]);
  });
  it("shows the catalog's ONE as the locale's one size", () => {
    expect(sizeLabel("ONE", { oneSize: "Único" })).toBe("Único");
    expect(sizeLabel("M", { oneSize: "Único" })).toBe("M");
  });
});

describe("price and rating", () => {
  it("splits the price in six, rounded to the nearest cent", () => {
    expect(installment(612.59)).toBe(102.1); // R$ 556,90 + 10%: 102,098 → 102,10, not 102,09
    expect(installment(212.19)).toBe(35.37);
    expect(installment(600)).toBe(100);
  });
  it("six installments stay within a few cents of the total, for any price", () => {
    for (let total = 1; total < 3000; total += 7.13) {
      const price = Math.round(total * 100) / 100;
      expect(Math.abs(installment(price) * 6 - price)).toBeLessThanOrEqual(0.03 + 1e-9);
    }
  });
  it("draws half stars", () => {
    expect(stars(3.5)).toEqual(["full", "full", "full", "half", "empty"]);
    expect(stars(null)).toEqual(["empty", "empty", "empty", "empty", "empty"]);
  });
});

describe("search query", () => {
  it("sends text, mode, locale, every ticked value and the switches", () => {
    const filters = { ...toggled(toggled(EMPTY_FILTERS, "color", "red"), "color", "navy"), waterproof: false, in_stock: true };
    const params = new URLSearchParams(searchQuery("s1", "jaqueta chuva", "combined", "pt-BR", filters));
    expect(params.get("q")).toBe("jaqueta chuva");
    expect(params.get("mode")).toBe("combined");
    expect(params.get("locale")).toBe("pt-BR");
    expect(params.getAll("color")).toEqual(["red", "navy"]);
    expect(params.get("waterproof")).toBe("false");
    expect(params.get("in_stock")).toBe("true");
  });
  it("leaves out switches that are off, and shows sold-out products by default", () => {
    const params = new URLSearchParams(searchQuery("s1", "", "exact", "en", EMPTY_FILTERS));
    expect(params.has("waterproof")).toBe(false);
    expect(params.has("in_stock")).toBe(false);
  });
});

describe("sold out last", () => {
  const tile = (id: string, units: number) => ({ id, units }) as ProductCard;
  it("keeps the search order and moves sold-out products to the end", () => {
    const { inStock, soldOut } = soldOutLast([tile("a", 0), tile("b", 3), tile("c", 1), tile("d", 0)]);
    expect(inStock.map((c) => c.id)).toEqual(["b", "c"]);
    expect(soldOut.map((c) => c.id)).toEqual(["a", "d"]);
  });
});

describe("narrowed (the menu's type and sold-out shelf)", () => {
  const coat = { ...card, id: "P-1", image: "wool-coat", units: 3 };
  const puffer = { ...card, id: "P-2", image: "puffer", units: 0 };
  const parka = { ...card, id: "P-3", image: "parka", units: 0 };

  it("keeps every card when nothing is narrowed", () => {
    expect(narrowed([coat, puffer, parka], NO_NARROWING)).toEqual([coat, puffer, parka]);
  });
  it("keeps only the chosen type", () => {
    expect(narrowed([coat, puffer, parka], { type: "puffer", soldOutOnly: false })).toEqual([puffer]);
  });
  it("keeps only sold-out cards, and both rules together", () => {
    expect(narrowed([coat, puffer, parka], { type: null, soldOutOnly: true })).toEqual([puffer, parka]);
    expect(narrowed([coat, puffer, parka], { type: "wool-coat", soldOutOnly: true })).toEqual([]);
  });
});
