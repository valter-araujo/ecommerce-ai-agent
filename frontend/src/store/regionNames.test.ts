import { describe, expect, it } from "vitest";
import { inRegion, REGION_NAME, regionName } from "./storeText";

const REGIONS = ["LATAM", "EU", "US", "APAC"];

describe("region names", () => {
  it("names every region in every language, never with an internal code", () => {
    for (const names of Object.values(REGION_NAME)) {
      expect(Object.keys(names).sort()).toEqual([...REGIONS].sort());
      for (const name of Object.values(names)) expect(["LATAM", "EU", "APAC"]).not.toContain(name);
    }
  });

  it("reads the same name on the chip and in the stock line", () => {
    expect(regionName("US", "es")).toBe("EE.\u00a0UU.");
    expect(inRegion("US", "es")).toBe("en EE.\u00a0UU.");
    expect(regionName("APAC", "es")).toBe("Singapur");
    expect(inRegion("US", "pt-BR")).toBe("nos EUA");
    expect(inRegion("EU", "pt-BR")).toBe("na Europa");
    expect(inRegion("LATAM", "en")).toBe("in Brazil");
  });
});
