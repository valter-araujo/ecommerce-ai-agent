// A short explanation on a mark, shown on hover, on keyboard focus and, on a phone, on tap (a tap focuses it).
// Esc hides it without moving the focus (WCAG 1.4.13). Marks drawn in SVG use MarkHintContext instead.
import { createContext, type KeyboardEvent, type ReactNode, useId, useState } from "react";

interface HintProps {
  text: string;
  /** A second, smaller line under the text (e.g. «for demo purposes only»). */
  note?: string;
  children: ReactNode;
  /** Off inside a button or summary: that control takes the focus, shows the hint and reads it with its text. */
  focusable?: boolean;
  side?: "top" | "right";
  /** "start" for an item at the left edge, so the hint is not cut. */
  align?: "center" | "start";
}

export function Hint({ text, note, children, focusable = true, side = "top", align = "center" }: HintProps) {
  const id = useId();
  const [dismissed, setDismissed] = useState(false);
  function dismissOnEscape(event: KeyboardEvent) {
    if (event.key !== "Escape" || dismissed) return;
    setDismissed(true);
    event.stopPropagation(); // the first Esc only hides the hint; the next one closes the dialog
  }
  return (
    <span
      className={`hint ${side} ${align}${dismissed ? " dismissed" : ""}`}
      tabIndex={focusable ? 0 : undefined}
      aria-describedby={focusable ? id : undefined}
      onKeyDown={dismissOnEscape}
      onMouseLeave={() => setDismissed(false)}
      onBlur={() => setDismissed(false)}
    >
      {children}
      <span id={id} role="tooltip" className="hint-tip" aria-hidden={focusable ? undefined : true}>
        {text}
        {note && <small className="hint-note">{note}</small>}
      </span>
      {/* Not focusable: the control around it (a row, a summary) reads the hint as part of its own text. */}
      {!focusable && <span className="visually-hidden">{note ? `${text}. ${note}` : text}</span>}
    </span>
  );
}

/** Shows or hides the hint of a mark drawn in SVG; the graph dialog draws it in HTML, over the drawing. */
export interface MarkHints {
  show: (text: string, mark: Element) => void;
  hide: () => void;
}

export const MarkHintContext = createContext<MarkHints | null>(null);
