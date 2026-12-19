// What each search mode does, in plain words, and the Atlas stage behind it. A hover or focus on a mode shows
// its own line (read as the button's description); the (i) button opens all three, which is also how a phone (no hover) reads them.
import { useEffect, useRef, useState } from "react";
import type { SearchMode } from "../api";
import { Icon } from "./Icon";
import type { StoreText } from "./storeText";

export const MODE_STAGE: Record<SearchMode, string> = { exact: "$search", smart: "$vectorSearch", combined: "$rankFusion" };
const MODES: SearchMode[] = ["exact", "smart", "combined"];

export function ModeTip({ s, mode }: { s: StoreText; mode: SearchMode }) {
  return (
    <span id={`mode-tip-${mode}`} className="mode-tip" aria-hidden="true">
      {s.modeHints[mode]} <code>{MODE_STAGE[mode]}</code>
      {". "}
      <small className="demo-note">{s.demoOnly}</small>
    </span>
  );
}

export function SearchModeHelp({ s, current }: { s: StoreText; current: SearchMode }) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    if (!open) return;
    const outside = (event: MouseEvent) => box.current?.contains(event.target as Node) || setOpen(false);
    const escape = (event: KeyboardEvent) => event.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", outside);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("mousedown", outside);
      document.removeEventListener("keydown", escape);
    };
  }, [open]);

  return (
    <span className="mode-help" ref={box}>
      <button type="button" className="mode-help-button" aria-expanded={open} aria-label={s.modeHelpTitle} onClick={() => setOpen(!open)}>
        <Icon name="info" size={16} />
      </button>
      {open && (
        <div className="mode-help-card" role="dialog" aria-label={s.modeHelpTitle}>
          <div className="mode-help-head">
            <b>{s.modeHelpTitle}</b>
            <button type="button" className="mode-help-close" aria-label={s.close} onClick={() => setOpen(false)}>
              <Icon name="x" size={16} />
            </button>
          </div>
          <dl>
            {MODES.map((mode) => (
              <div key={mode} className={mode === current ? "on" : ""}>
                <dt>
                  {s.modes[mode]} <code>{MODE_STAGE[mode]}</code>
                  {mode === current && <span className="in-use"> · {s.modeInUse}</span>}
                </dt>
                <dd>{s.modeHints[mode]}</dd>
              </div>
            ))}
          </dl>
          <small className="demo-note">{s.demoOnly}</small>
        </div>
      )}
    </span>
  );
}
