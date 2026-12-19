import { describe, expect, it } from "vitest";
import { STORE_TEXT } from "./storeText";

describe("combined search strip", () => {
  it("reads naturally with plural, singular and zero", () => {
    const pt = STORE_TEXT["pt-BR"].why.strip;
    expect(pt(7, 5, 3)).toBe("Busca exata achou 7 · Busca inteligente trouxe os 5 mais parecidos · 3 aparecem nas\u00a0duas");
    expect(pt(1, 1, 1)).toBe("Busca exata achou 1 · Busca inteligente trouxe o mais parecido · 1 aparece nas\u00a0duas");
    expect(pt(0, 0, 0)).toBe("Busca exata não achou nenhum · Busca inteligente não trouxe nenhum · nenhum aparece nas\u00a0duas");
    expect(STORE_TEXT.es.why.strip(0, 5, 0)).toBe(
      "Búsqueda exacta no encontró ninguno · Búsqueda inteligente trajo los 5 más parecidos · ninguno aparece en las\u00a0dos",
    );
    expect(STORE_TEXT.en.why.strip(7, 5, 1)).toBe("Exact search found 7 · Smart search found the 5 most similar · 1 appears in\u00a0both");
  });
});
