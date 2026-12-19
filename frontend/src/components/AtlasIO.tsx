// Phone: what the last answer read, wrote and decided in Atlas, the first rows with a button for the rest.
// The projector shows the same trace as the graph (TurnPanel).
import { useState } from "react";
import type { Step } from "../atlasIO";
import { totalMs } from "../atlasIO";
import type { Messages } from "../i18n";

const COLLAPSED_ROWS = 3;

export function AtlasIO({ t, steps }: { t: Messages; steps: Step[] }) {
  return (
    <section aria-label={t.answerPath} className="atlas-io compact">
      <h2>
        {t.answerPath} {steps.length > 0 && <span className="meta">{t.lastAnswer(steps.length, totalMs(steps))}</span>}
      </h2>
      {steps.length === 0 && <p className="io-empty">{t.emptyIO}</p>}
      <PhoneSteps t={t} steps={steps} />
    </section>
  );
}

function PhoneSteps({ t, steps }: { t: Messages; steps: Step[] }) {
  const [open, setOpen] = useState(false);
  const shown = open ? steps : steps.slice(0, COLLAPSED_ROWS);
  return (
    <>
      <ol>
        {shown.map((step, index) => (
          <li key={index} className={`step op-${step.op.toLowerCase()}`}>
            <span className="op">{opLabel(t, step.op)}</span>
            <span className="what">
              <span className="target">{step.target}</span>
              <span className="detail">{step.detail}</span>
            </span>
          </li>
        ))}
      </ol>
      {steps.length > COLLAPSED_ROWS && (
        <button type="button" className="link-button" aria-expanded={open} onClick={() => setOpen(!open)}>
          {open ? t.fewerSteps : t.allSteps(steps.length)}
        </button>
      )}
    </>
  );
}

/** The verb in the screen's language: «lê» / «lee» / «reads», never the raw READ. */
function opLabel(t: Messages, op: string): string {
  const verbs: Record<string, string> = { READ: t.readVerb, WRITE: t.writeVerb, DECIDE: t.decidedVerb };
  return verbs[op] ?? op;
}
