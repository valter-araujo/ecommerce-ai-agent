// What the last answer read, wrote and decided in Atlas: the core of the demo.
import { useState } from "react";
import type { Step } from "../atlasIO";
import { totalMs } from "../atlasIO";
import type { Messages } from "../i18n";

const COLLAPSED_ROWS = 3;

export function AtlasIO({ t, steps, compact }: { t: Messages; steps: Step[]; compact: boolean }) {
  const [open, setOpen] = useState(false);
  const shown = compact && !open ? steps.slice(0, COLLAPSED_ROWS) : steps;
  return (
    <section aria-label="Atlas I/O" className={compact ? "atlas-io compact" : "atlas-io"}>
      <h2>
        Atlas I/O {steps.length > 0 && <span className="meta">{t.lastAnswer(steps.length, totalMs(steps))}</span>}
      </h2>
      {steps.length === 0 && <p className="io-empty">{t.emptyIO}</p>}
      <ol>
        {shown.map((step, index) => (
          <li key={index} className={`step op-${step.op.toLowerCase()}`}>
            {!compact && <span className="node">{step.node}</span>}
            <span className="op">{step.op}</span>
            <span className="what">
              <span className="target">{step.target}</span>
              <span className="detail">{step.detail}</span>
            </span>
            {!compact && <span className="ms">{step.ms} ms</span>}
          </li>
        ))}
      </ol>
      {compact && steps.length > COLLAPSED_ROWS && (
        <button type="button" className="link-button" aria-expanded={open} onClick={() => setOpen(!open)}>
          {open ? t.fewerSteps : t.allSteps(steps.length)}
        </button>
      )}
      {!compact && <p className="io-footer">{t.ioFooter}</p>}
    </section>
  );
}
