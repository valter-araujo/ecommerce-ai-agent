import { describe, expect, it } from "vitest";
import { isNearBottom } from "./stickToBottom";
describe("isNearBottom", () => {
    it("is true at the end of the list and just above it", () => {
        expect(isNearBottom({ scrollHeight: 1000, scrollTop: 600, clientHeight: 400 })).toBe(true);
        expect(isNearBottom({ scrollHeight: 1000, scrollTop: 540, clientHeight: 400 })).toBe(true);
    });
    it("is false when the reader scrolled up to an earlier answer", () => {
        expect(isNearBottom({ scrollHeight: 1000, scrollTop: 100, clientHeight: 400 })).toBe(false);
    });
});
