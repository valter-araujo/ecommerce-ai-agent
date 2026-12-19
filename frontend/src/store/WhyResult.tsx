// «Por que este resultado?» (approved 19/12): in the combined search, each card says where it came in the
// Exact and the Smart search; a tap opens the explanation, with the $rankFusion formula on the query strip.
import { useEffect, useRef } from "react";
import { BrandIcon } from "../components/BrandMarks";
import { Hint } from "../components/Hint";
import type { FusedSearch, FusionCounts } from "../api";
import { Icon } from "./Icon";
import type { StoreText } from "./storeText";
import { foundBy, fusionFormula, type Ranks, rankBar } from "./whyResult";

const SEARCH_LABEL: Record<FusedSearch, "exact" | "smart"> = { words: "exact", meaning: "smart" };

export interface WhyProps {
  ranks: Ranks;
  position: number; // 1-based, in the shown results
  total: number;
  fusion: FusionCounts | null;
  open: boolean;
  onToggle: () => void;
}

/** The line on the card: «Por que aqui? › Exata 1º · Inteligente 2º». */
export function WhyLine({ s, why, name }: { s: StoreText; why: WhyProps; name: string }) {
  const rank = (search: FusedSearch) => (why.ranks[search] === null ? s.why.missing : s.why.rank(why.ranks[search]!));
  return (
    <button type="button" className={why.open ? "why-line open" : "why-line"} aria-expanded={why.open} aria-label={`${s.why.title} ${name}`} onClick={why.onToggle}>
      <span className="why-link">
        {s.why.link} <Icon name="chevron-right" size={12} />
      </span>
      <span className="why-ranks">
        {s.modes.exact} <b>{rank("words")}</b> · {s.modes.smart} <b>{rank("meaning")}</b>
      </span>
    </button>
  );
}

/** The explanation: one bar per search, and the fusion score as MongoDB Atlas computed it. */
export function WhyPanel({ s, locale, why, name }: { s: StoreText; locale: string; why: WhyProps; name: string }) {
  const close = useRef<HTMLButtonElement>(null);
  const { onToggle } = why;
  useEffect(() => close.current?.focus(), []);
  useEffect(() => {
    const onEscape = (event: KeyboardEvent) => event.key === "Escape" && onToggle();
    window.addEventListener("keydown", onEscape);
    return () => window.removeEventListener("keydown", onEscape);
  }, [onToggle]);
  const totals: Record<FusedSearch, number> = { words: why.fusion?.words ?? why.total, meaning: why.fusion?.meaning ?? why.total };
  return (
    <>
    {/* Phone: the sheet dims the grid behind it; a tap there closes it. */}
    <div className="why-scrim" aria-hidden="true" onClick={onToggle} />
    <div className="why-panel" role="dialog" aria-label={`${s.why.title} ${name}`}>
      <div className="why-head">
        <span>
          <small>{s.why.title}</small>
          <b>{name}</b>
        </span>
        <button ref={close} type="button" className="ghost-x" aria-label={s.close} onClick={why.onToggle}>
          <Icon name="x" size={16} />
        </button>
      </div>
      <p className="why-lead">
        {s.why.placed(why.position, why.total)}
        {s.why.lead[foundBy(why.ranks)]}
      </p>
      {(["words", "meaning"] as const).map((search) => {
        const rank = why.ranks[search];
        const found = rank !== null;
        return (
          <div key={search} className="why-search">
            <span className="why-name">{s.modes[SEARCH_LABEL[search]]}</span>
            <span className="why-bar" aria-hidden="true">
              <i style={{ width: `${rankBar(rank, totals[search]) * 100}%` }} />
            </span>
            <span className={found ? "why-rank" : "why-rank muted"}>{found ? s.why.rankOf(rank, totals[search]) : s.why.notIn}</span>
            <small>{search === "words" ? (found ? s.why.wordsYes : s.why.wordsNo) : found ? s.why.meaningYes : s.why.meaningNo}</small>
          </div>
        );
      })}
      <div className="why-formula">
        <span className="atlas-k">
          <Hint text={s.atlasHint} align="start">
            <BrandIcon brand="mongodb" size={14} />
          </Hint>
          {s.queryPath} <code>$rankFusion</code>
        </span>
        <code>
          {s.why.score} {fusionFormula(why.ranks, locale)}
        </code>
      </div>
    </div>
    </>
  );
}
