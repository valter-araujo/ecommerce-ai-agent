import { describe, expect, it } from "vitest";
import { ApiError } from "./api";
import { errorOf, PAUSED_DETAIL } from "./conversation";

describe("errorOf", () => {
  it("reads the daily spend cap as a pause, not as a failure", () => {
    expect(errorOf(new ApiError(429, PAUSED_DETAIL))).toBe("paused");
  });

  it("treats any other refusal as a generic error", () => {
    expect(errorOf(new ApiError(429, "the demo was just reset; wait a moment"))).toBe("generic");
    expect(errorOf(new ApiError(503, "agent not available"))).toBe("generic");
    expect(errorOf(new Error("network"))).toBe("generic");
  });
});
