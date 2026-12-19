// «Por que este resultado?»: what $rankFusion's scoreDetails say about one product of the combined search.
import type { FusedSearch, ProductCard } from "../api";

export const RRF_K = 60; // MongoDB's reciprocal rank fusion constant: score = Σ 1 / (60 + rank)
export const FUSED: FusedSearch[] = ["words", "meaning"];
export type Ranks = Record<FusedSearch, number | null>;

/** Which searches found the product: both, or the one that did. */
export function foundBy(ranks: Ranks): "both" | FusedSearch {
  if (ranks.words !== null && ranks.meaning !== null) return "both";
  return ranks.words !== null ? "words" : "meaning";
}

/** The formula as the strip shows it: «1/(60+1) + 1/(60+2) = 0,0325», in the shopper's number format. */
export function fusionFormula(ranks: Ranks, locale: string): string {
  const found = FUSED.map((search) => ranks[search]).filter((rank): rank is number => rank !== null);
  const score = found.reduce((sum, rank) => sum + 1 / (RRF_K + rank), 0);
  const terms = found.map((rank) => `1/(${RRF_K}+${rank})`).join(" + ");
  return `${terms} = ${score.toLocaleString(locale, { minimumFractionDigits: 4, maximumFractionDigits: 4 })}`;
}

/** How full the bar of one search is: 1 for the first, less further down, 0 when not found. */
export function rankBar(rank: number | null, total: number): number {
  if (rank === null || total <= 0) return 0;
  return Math.max(0.08, 1 - (rank - 1) / Math.max(total, rank));
}

export const hasRanks = (card: ProductCard): card is ProductCard & { ranks: Ranks } => Boolean(card.ranks);
