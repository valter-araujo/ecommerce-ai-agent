// «Por que este resultado?» (approved 19/12): in the combined search, each card says where it came in the
// Exact and the Smart search; a tap opens the explanation, with the fusion formula on the query strip.
// «Combinar por: Posição | Nota» (approved 19/12) switches the merge between $rankFusion and $scoreFusion.
import { type KeyboardEvent as ReactKeyboardEvent, type ReactNode, useEffect, useRef } from "react";
import { BrandIcon } from "../components/BrandMarks";
import { Hint } from "../components/Hint";
import type { Fusion, FusedSearch, FusionCounts } from "../api";
import { Icon } from "./Icon";
import type { StoreText } from "./storeText";
import { type FoundBy, foundBy, fusionFormula, noteBar, noteText, rankBar, scoreFormula } from "./whyResult";

const SEARCH_LABEL: Record<FusedSearch, "exact" | "smart"> = { words: "exact", meaning: "smart" };
const FUSIONS: Fusion[] = ["rank", "score"];
export const FUSION_STAGE: Record<Fusion, string> = { rank: "$rankFusion", score: "$scoreFusion" };

export interface WhyProps {
  by: Fusion;
  found: FoundBy; // per search: the rank (by rank) or the normalized score (by score)
  position: number; // 1-based, in the shown results
  total: number;
  fusion: FusionCounts | null;
  moved: number; // places gained (+) or lost (-) when the merge just changed; 0 otherwise
  flat: FusedSearch | null; // the search whose scores barely differ, by score: the other one decides
  open: boolean;
  onToggle: () => void;
}

/** One search's value on the card: «2º» by rank, «0,94» by score, «–» when it did not find the product. */
function valueOf(s: StoreText, why: WhyProps, search: FusedSearch, locale: string): string {
  const value = why.found[search];
  if (value === null) return s.why.missing;
  return why.by === "score" ? noteText(value, locale) : s.why.rank(value);
}

/** The line on the card: «Por que aqui? › Exata 1º · Inteligente 2º», with ↑2 for a moment after a switch. */
export function WhyLine({ s, why, name, locale }: { s: StoreText; why: WhyProps; name: string; locale: string }) {
  return (
    <button type="button" className={why.open ? "why-line open" : "why-line"} aria-expanded={why.open} aria-label={`${s.why.title} ${name}`} onClick={why.onToggle}>
      <span className="why-link">
        {s.why.link} <Icon name="chevron-right" size={12} />
        {why.moved !== 0 && (
          <span className={why.moved > 0 ? "why-moved up" : "why-moved down"} aria-hidden="true">
            {why.moved > 0 ? `↑${why.moved}` : `↓${-why.moved}`}
          </span>
        )}
      </span>
      <span className="why-ranks">
        {s.modes.exact} <b>{valueOf(s, why, "words", locale)}</b> · {s.modes.smart} <b>{valueOf(s, why, "meaning", locale)}</b>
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
  const byScore = why.by === "score";
  const totals: Record<FusedSearch, number> = { words: why.fusion?.words ?? why.total, meaning: why.fusion?.meaning ?? why.total };
  const decider = why.flat && foundBy(why.found) === "both" ? (why.flat === "meaning" ? "words" : "meaning") : null;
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
        {why.moved === 0 ? s.why.placed(why.position, why.total) : s.why.movedTo(why.position + why.moved, why.position)}
        {byScore ? s.why.byScoreLead : s.why.lead[foundBy(why.found)]}
        {decider && ` ${s.why.decides(s.modes[SEARCH_LABEL[why.flat!]], s.modes[SEARCH_LABEL[decider]])}`}
      </p>
      {(["words", "meaning"] as const).map((search) => {
        const value = why.found[search];
        const found = value !== null;
        const bar = byScore ? noteBar(value) : rankBar(value, totals[search]);
        const label = !found ? (byScore ? s.why.notInZero : s.why.notIn) : byScore ? s.why.note(noteText(value, locale)) : s.why.rankOf(value, totals[search]);
        return (
          <div key={search} className="why-search">
            <span className="why-name">{s.modes[SEARCH_LABEL[search]]}</span>
            <span className="why-bar" aria-hidden="true">
              <i style={{ width: `${bar * 100}%` }} />
            </span>
            <span className={found ? "why-rank" : "why-rank muted"}>{label}</span>
            <small>{search === "words" ? (found ? s.why.wordsYes : s.why.wordsNo) : found ? s.why.meaningYes : s.why.meaningNo}</small>
          </div>
        );
      })}
      <div className="why-formula">
        <span className="atlas-k">
          <Hint text={s.atlasHint} align="start">
            <BrandIcon brand="mongodb" size={14} />
          </Hint>
          <code>{FUSION_STAGE[why.by]}</code>
          {byScore && <span className="why-method">· sigmoid · {s.why.average}</span>}
        </span>
        <code>
          {s.why.score} {byScore ? scoreFormula(why.found, locale) : fusionFormula(why.found, locale)}
        </code>
      </div>
    </div>
    </>
  );
}

/** The small window under «Combinada»: closes on Escape or a click outside it. */
export function FusionPopover({ onClose, children }: { onClose: () => void; children: ReactNode }) {
  const box = useRef<HTMLDivElement | null>(null);
  useEffect(() => {
    const outside = (event: MouseEvent) => {
      const target = event.target as HTMLElement;
      if (!box.current?.contains(target) && !target.closest(".modes button")) onClose();
    };
    const escape = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    document.addEventListener("mousedown", outside);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("mousedown", outside);
      document.removeEventListener("keydown", escape);
    };
  }, [onClose]);
  return (
    <div ref={box} className="fusion-pop">
      {children}
    </div>
  );
}

/** «Combinar por: Posição | Nota»: radio buttons with arrow keys, only the chosen one in the Tab order. */
export function FusionSwitch({ s, value, onChange }: { s: StoreText; value: Fusion; onChange: (fusion: Fusion) => void }) {
  const buttons = useRef<Record<Fusion, HTMLButtonElement | null>>({ rank: null, score: null });
  const onKey = (event: ReactKeyboardEvent) => {
    if (!["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"].includes(event.key)) return;
    event.preventDefault();
    const next = value === "rank" ? "score" : "rank";
    onChange(next);
    buttons.current[next]?.focus();
  };
  return (
    <span className="fusion-switch" role="radiogroup" aria-label={s.why.combineBy} onKeyDown={onKey}>
      <span className="fusion-switch-label" aria-hidden="true">
        {s.why.combineBy}
      </span>
      {FUSIONS.map((fusion) => (
        <button
          key={fusion}
          ref={(button) => {
            buttons.current[fusion] = button;
          }}
          type="button"
          role="radio"
          aria-checked={value === fusion}
          tabIndex={value === fusion ? 0 : -1}
          className={value === fusion ? "on" : ""}
          title={FUSION_STAGE[fusion]}
          onClick={() => onChange(fusion)}
        >
          {fusion === "rank" ? s.why.byRank : s.why.byScore}
        </button>
      ))}
    </span>
  );
}
