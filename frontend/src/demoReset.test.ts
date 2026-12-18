import { describe, expect, it } from "vitest";
import { ApiError } from "./api";
import { resetNotice } from "./demoReset";
import { MESSAGES } from "./i18n";

const t = MESSAGES["pt-BR"];
const done = { purchases_removed: 2, shipments_removed: 1, events_removed: 5, feedback_removed: 0, stock_rows_restored: 3, demo_order_id: "ORD-199001" };

describe("resetNotice", () => {
  it("tells how many live purchases were deleted", () => {
    expect(resetNotice(t, done)).toBe("Demo reiniciada: 2 compras apagadas, estoque restaurado, ORD-199001 em placed.");
  });
  it("uses the singular for one purchase", () => {
    expect(resetNotice(t, { ...done, purchases_removed: 1 })).toContain("1 compra apagada,");
  });
  it("asks to wait when the demo was just reset", () => {
    expect(resetNotice(t, new ApiError(429, "wait"))).toBe(t.resetWait);
  });
  it("says the reset is off when the demo_reset user is missing", () => {
    expect(resetNotice(t, new ApiError(503, "off"))).toBe(t.resetOff);
  });
  it("falls back to the generic error otherwise", () => {
    expect(resetNotice(t, new Error("network"))).toBe(t.errorGeneric);
  });
});
