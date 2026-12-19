import { type KeyboardEvent, type ReactNode, useContext } from "react";
import { MarkHintContext } from "./Hint";

// The two vendors' marks in the graph: the MongoDB leaf where a step touches Atlas and the OpenAI mark where it
// calls the model. Official shapes (leaf from Simple Icons, CC0; OpenAI mark as in the slides), never recoloured:
// the leaf keeps MongoDB green, the OpenAI mark is monochrome in the text colour.
const LEAF =
  "M17.193 9.555c-1.264-5.58-4.252-7.414-4.573-8.115-.28-.394-.53-.954-.735-1.44-.036.495-.055.685-.523 1.184-.723.566-4.438 3.682-4.74 10.02-.282 5.912 4.27 9.435 4.888 9.884l.07.05A73.49 73.49 0 0111.91 24h.481c.114-1.032.284-2.056.51-3.07.417-.296.604-.463.85-.693a11.342 11.342 0 003.639-8.464c.01-.814-.103-1.662-.197-2.218zm-5.336 8.195s0-8.291.275-8.29c.213 0 .49 10.695.49 10.695-.381-.045-.765-1.76-.765-2.405z";
const OPENAI = "M22.282 9.821a6 6 0 0 0-.516-4.91 6.05 6.05 0 0 0-6.51-2.9A6.065 6.065 0 0 0 4.981 4.18a6 6 0 0 0-3.998 2.9 6.05 6.05 0 0 0 .743 7.097 5.98 5.98 0 0 0 .51 4.911 6.05 6.05 0 0 0 6.515 2.9A6 6 0 0 0 13.26 24a6.06 6.06 0 0 0 5.772-4.206 6 6 0 0 0 3.997-2.9 6.06 6.06 0 0 0-.747-7.073M13.26 22.43a4.48 4.48 0 0 1-2.876-1.04l.141-.081 4.779-2.758a.8.8 0 0 0 .392-.681v-6.737l2.02 1.168a.07.07 0 0 1 .038.052v5.583a4.504 4.504 0 0 1-4.494 4.494M3.6 18.304a4.47 4.47 0 0 1-.535-3.014l.142.085 4.783 2.759a.77.77 0 0 0 .78 0l5.843-3.369v2.332a.08.08 0 0 1-.033.062L9.74 19.95a4.5 4.5 0 0 1-6.14-1.646M2.34 7.896a4.5 4.5 0 0 1 2.366-1.973V11.6a.77.77 0 0 0 .388.677l5.815 3.354-2.02 1.168a.08.08 0 0 1-.071 0l-4.83-2.786A4.504 4.504 0 0 1 2.34 7.872zm16.597 3.855-5.833-3.387L15.119 7.2a.08.08 0 0 1 .071 0l4.83 2.791a4.494 4.494 0 0 1-.676 8.105v-5.678a.79.79 0 0 0-.407-.667m2.01-3.023-.141-.085-4.774-2.782a.78.78 0 0 0-.785 0L9.409 9.23V6.897a.07.07 0 0 1 .028-.061l4.83-2.787a4.5 4.5 0 0 1 6.68 4.66zm-12.64 4.135-2.02-1.164a.08.08 0 0 1-.038-.057V6.075a4.5 4.5 0 0 1 7.375-3.453l-.142.08L8.704 5.46a.8.8 0 0 0-.393.681zm1.097-2.365 2.602-1.5 2.607 1.5v2.999l-2.597 1.5-2.607-1.5Z";

interface MarkProps {
  x: number;
  y: number; // top edge
  size: number;
  /** What the mark means, shown on hover, focus or tap (inside the graph dialog). */
  hint?: string;
}

/** MongoDB's leaf, in SVG coordinates (inside the graph drawing). */
export function MongoLeaf({ x, y, size, hint }: MarkProps) {
  return <VendorMark className="mongo-leaf" d={LEAF} x={x} y={y} size={size} hint={hint} />;
}

/** OpenAI's mark, in SVG coordinates. */
export function OpenAIMark({ x, y, size, hint }: MarkProps) {
  return <VendorMark className="openai-mark" d={OPENAI} x={x} y={y} size={size} hint={hint} />;
}

function VendorMark({ className, d, x, y, size, hint }: MarkProps & { className: string; d: string }) {
  return (
    <g className={className} transform={`translate(${x} ${y}) scale(${size / 24})`} {...useMarkHint(hint)}>
      {/* A clear square under the shape, so the hint shows anywhere on the mark, not only on its ink. */}
      <rect className="mark-hit" width="24" height="24" />
      <path d={d} />
    </g>
  );
}

/** SVG content that shows a hint like the marks do (the «(RAG)» on the retrieve node). */
export function HintedGroup({ hint, children }: { hint: string; children: ReactNode }) {
  return <g {...useMarkHint(hint)}>{children}</g>;
}

/** With a hint, the mark can take the focus and shows its hint on hover, focus or tap; Esc hides it. */
function useMarkHint(hint?: string) {
  const hints = useContext(MarkHintContext);
  if (!hint || !hints) return { "aria-hidden": true };
  const show = (event: { currentTarget: Element }) => hints.show(hint, event.currentTarget);
  return {
    tabIndex: 0,
    role: "img",
    "aria-label": hint,
    onMouseEnter: show,
    onFocus: show,
    onClick: show,
    onMouseLeave: hints.hide,
    onBlur: hints.hide,
    onKeyDown: (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      hints.hide();
      event.stopPropagation();
    },
  };
}

// Our own marks for the layers that are not vendors, drawn as outlines in the text colour:
// the front-end (a screen: where the question is typed), the agent (LangGraph) and a backend rule («</>»).
const OUTLINES = {
  frontend: ["M4 3h16a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z", "M8 21h8", "M12 17v4"],
  phone: ["M7 2h10a2 2 0 0 1 2 2v16a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2z", "M12 18h.01"], // Lucide «smartphone»
  agent: ["M12 8V4H8", "M6 8h12a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2z", "M2 14h2", "M20 14h2", "M15 13v2", "M9 13v2"],
  backend: ["m18 16 4-4-4-4", "m6 8-4 4 4 4", "m14.5 4-5 16"],
};
export type Layer = keyof typeof OUTLINES;

/** A layer's mark, in SVG coordinates. */
export function LayerMark({ layer, x, y, size, hint }: MarkProps & { layer: Layer }) {
  return (
    <g className="layer-mark" transform={`translate(${x} ${y}) scale(${size / 24})`} {...useMarkHint(hint)}>
      <rect className="mark-hit" width="24" height="24" />
      {OUTLINES[layer].map((d) => (
        <path key={d} d={d} />
      ))}
    </g>
  );
}

type Brand = "mongodb" | "openai" | Layer;

/** The same marks as small inline icons, for HTML (the legend, the Atlas I/O rows). */
export function BrandIcon({ brand, size = 16 }: { brand: Brand; size?: number }) {
  if (brand in OUTLINES)
    return (
      <svg width={size} height={size} viewBox="0 0 24 24" aria-hidden="true" className="layer-mark">
        {OUTLINES[brand as Layer].map((d) => (
          <path key={d} d={d} />
        ))}
      </svg>
    );
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" aria-hidden="true" className={brand === "mongodb" ? "mongo-leaf" : "openai-mark"}>
      <path d={brand === "mongodb" ? LEAF : OPENAI} />
    </svg>
  );
}
