import { describe, expect, it } from "vitest";
import { inRegion, marketName, REGION_NAME, regionName } from "./storeText";

const REGIONS = ["LATAM", "EU", "US", "APAC"];

describe("region names", () => {
  it("names every stock region in every language, never with an internal code", () => {
    for (const names of Object.values(REGION_NAME)) {
      expect(Object.keys(names).sort()).toEqual([...REGIONS].sort());
      for (const name of Object.values(names)) expect(REGIONS).not.toContain(name);
    }
  });

  it("reads the stock line with the region and its preposition", () => {
    expect(inRegion("US", "es")).toBe("en Norteamérica");
    expect(inRegion("US", "pt-BR")).toBe("na América do Norte");
    expect(inRegion("LATAM", "pt-BR")).toBe("no Brasil");
    expect(inRegion("APAC", "en")).toBe("in Singapore");
    expect(inRegion("APAC", "pt-BR")).toBe("em Singapura");
    expect(regionName("EU", "es")).toBe("Europa");
  });

  it("keeps each customer's own region on the chip: Mexico is LATAM, though it ships from North America", () => {
    const cards = [
      { region: "LATAM", market: "LATAM" }, // Ana, Brazil
      { region: "US", market: "LATAM" }, // Diego, Mexico
      { region: "EU", market: "EU" }, // Javier, Spain
      { region: "US", market: "US" }, // Ethan, USA
      { region: "APAC", market: "APAC" }, // Marcus, Singapore
    ];
    expect(cards.map((card) => marketName(card, "pt-BR"))).toEqual(["LATAM", "LATAM", "Europa", "América do Norte", "APAC"]);
    expect(cards.map((card) => marketName(card, "en"))).toEqual(["LATAM", "LATAM", "Europe", "North America", "APAC"]);
    expect(cards.map((card) => marketName(card, "es"))).toEqual(["LATAM", "LATAM", "Europa", "Norteamérica", "APAC"]);
  });
});
