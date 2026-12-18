import { describe, expect, it } from "vitest";
import { whatsAppPieces } from "./whatsappText";

describe("whatsAppPieces", () => {
  it("turns *bold* into a bold piece between plain ones", () => {
    expect(whatsAppPieces("Your order *ORD-100006* is in transit")).toEqual([
      { text: "Your order ", bold: false },
      { text: "ORD-100006", bold: true },
      { text: " is in transit", bold: false },
    ]);
  });

  it("keeps a lone asterisk and text without markup as typed", () => {
    expect(whatsAppPieces("5 * 3 items")).toEqual([{ text: "5 * 3 items", bold: false }]);
  });

  it("never makes a bold piece across lines", () => {
    expect(whatsAppPieces("*a\nb*")).toEqual([{ text: "*a\nb*", bold: false }]);
  });
});
