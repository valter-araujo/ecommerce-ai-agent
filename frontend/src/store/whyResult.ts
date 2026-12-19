// «Por que este resultado?»: what the fusion stage's scoreDetails say about one product of the combined search.
// By rank ($rankFusion) each search gives a position; by score ($scoreFusion) each gives a normalized score.
import type { Fusion, FusedSearch, ProductCard } from "../api";

export const RRF_K = 60; // MongoDB's reciprocal rank fusion constant: score = Σ 1 / (60 + rank)
export const FUSED: FusedSearch[] = ["words", "meaning"];
export type Ranks = Record<FusedSearch, number | null>;
/** Per search: the rank (by rank) or the normalized score (by score); null where the search did not find it. */
export type FoundBy = Record<FusedSearch, number | null>;
// Scores of one search closer than this across the list do not tell products apart: the other search decides.
const FLAT_SPREAD = 0.05;

/** Which searches found the product: both, or the one that did. */
export function foundBy(found: FoundBy): "both" | FusedSearch {
  if (found.words !== null && found.meaning !== null) return "both";
  return found.words !== null ? "words" : "meaning";
}

const decimals = (value: number, locale: string, digits: number) =>
  value.toLocaleString(locale, { minimumFractionDigits: digits, maximumFractionDigits: digits });

/** The formula as the strip shows it: «1/(60+1) + 1/(60+2) = 0,0325», in the shopper's number format. */
export function fusionFormula(ranks: Ranks, locale: string): string {
  const found = FUSED.map((search) => ranks[search]).filter((rank): rank is number => rank !== null);
  const score = found.reduce((sum, rank) => sum + 1 / (RRF_K + rank), 0);
  const terms = found.map((rank) => `1/(${RRF_K}+${rank})`).join(" + ");
  return `${terms} = ${decimals(score, locale, 4)}`;
}

/** The average $scoreFusion takes: «(0,94 + 0,66) / 2 = 0,80»; a search that did not find it counts 0. */
export function scoreFormula(notes: FoundBy, locale: string): string {
  const values = FUSED.map((search) => notes[search] ?? 0);
  const average = values.reduce((sum, value) => sum + value, 0) / values.length;
  return `(${values.map((value) => decimals(value, locale, 2)).join(" + ")}) / ${values.length} = ${decimals(average, locale, 2)}`;
}

/** A normalized score as the card shows it: «0,94». */
export const noteText = (note: number, locale: string) => decimals(note, locale, 2);

/** How full the bar of one search is: 1 for the first, less further down, 0 when not found. */
export function rankBar(rank: number | null, total: number): number {
  if (rank === null || total <= 0) return 0;
  return Math.max(0.08, 1 - (rank - 1) / Math.max(total, rank));
}

/** By score the bar is the score itself (0..1). */
export const noteBar = (note: number | null): number => (note === null ? 0 : Math.max(0.04, Math.min(1, note)));

/** What the card's «Por que aqui?» reads: its ranks or its scores, by how the list was merged. */
export function whyOf(card: ProductCard, by: Fusion): FoundBy | null {
  return (by === "score" ? card.notes : card.ranks) ?? null;
}

/** The search whose scores barely change across the list, if any: there the other search decides the order. */
export function flatSearch(cards: ProductCard[]): FusedSearch | null {
  for (const search of FUSED) {
    const notes = cards.map((card) => card.notes?.[search]).filter((note): note is number => typeof note === "number");
    if (notes.length > 1 && Math.max(...notes) - Math.min(...notes) < FLAT_SPREAD) return search;
  }
  return null;
}

/** How many places each product moved when the merge changed: positive is up. */
export function movesBetween(before: ProductCard[], after: ProductCard[]): Record<string, number> {
  const was = new Map(before.map((card, index) => [card.id, index]));
  const moves: Record<string, number> = {};
  after.forEach((card, index) => {
    const old = was.get(card.id);
    if (old !== undefined && old !== index) moves[card.id] = old - index;
  });
  return moves;
}
