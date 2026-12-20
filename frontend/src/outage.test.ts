import { describe, expect, it } from "vitest";
import { ApiError } from "./api";
import { outageOf } from "./outage";

describe("outageOf", () => {
  it("names Atlas when the API says the database did not answer", () => {
    expect(outageOf(new ApiError(503, "the database (MongoDB Atlas) did not answer", "atlas"))).toBe("atlas");
  });
  it("names the API when the proxy finds no API or the browser reaches no server", () => {
    expect(outageOf(new ApiError(502, "Bad Gateway"))).toBe("api");
    expect(outageOf(new ApiError(504, "Gateway Timeout"))).toBe("api");
    expect(outageOf(new TypeError("Failed to fetch"))).toBe("api");
  });
  it("leaves other failures to the screen's own message", () => {
    expect(outageOf(new ApiError(503, "the language model did not answer", "llm"))).toBeNull();
    expect(outageOf(new ApiError(404, "no such product"))).toBeNull();
    expect(outageOf(new ApiError(503, "store off: no retail_ro password"))).toBeNull();
  });
});
