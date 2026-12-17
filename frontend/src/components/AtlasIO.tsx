// What the last answer read, wrote and decided in Atlas: the core of the demo.
// Phone: the first rows, with a button for the rest. Projector: one line per step, a click shows its detail.
import { useState } from "react";
import type { Step } from "../atlasIO";
import { totalMs } from "../atlasIO";
import type { Messages } from "../i18n";

const COLLAPSED_ROWS = 3;

export function AtlasIO({ t, steps, compact }: { t: Messages; steps: Step[]; compact: boolean }) {
  return (
    <section aria-label="Atlas I/O" className={compact ? "atlas-io compact" : "atlas-io"}>
      <h2>
        Atlas I/O {steps.length > 0 && <span className="meta">{t.lastAnswer(steps.length, totalMs(steps))}</span>}
      </h2>
      {steps.length === 0 && <p className="io-empty">{t.emptyIO}</p>}
      {compact ? <PhoneSteps t={t} steps={steps} /> : <ProjectorSteps steps={steps} />}
      {!compact && <p className="io-footer">{t.ioFooter}</p>}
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
            <span className="op">{step.op}</span>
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

function ProjectorSteps({ steps }: { steps: Step[] }) {
  const [openRow, setOpenRow] = useState<number | null>(null);
  return (
    <ol className="io-rows">
      {steps.map((step, index) => {
        const open = openRow === index;
        return (
          <li key={index} className={`op-${step.op.toLowerCase()}`}>
            <button type="button" aria-expanded={open} onClick={() => setOpenRow(open ? null : index)}>
              <span className="op">{step.op}</span>
              <span className="target">
                {step.target} <span className="node">· {step.node}</span>
              </span>
              <span className="ms">
                {step.ms} ms <span aria-hidden="true">{open ? "▾" : "▸"}</span>
              </span>
            </button>
            {open && <p className="detail">{step.detail}</p>}
          </li>
        );
      })}
    </ol>
  );
}
