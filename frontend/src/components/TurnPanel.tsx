// Projector "Atlas I/O" (v4): the last answer as the graph walked it, one row per node.
// Sentence, meta, two memory chips, rows; technical details only in the drawer of a clicked row.
import { useState } from "react";
import {
  customerChip,
  customerMemory,
  drawerLines,
  formatMs,
  type LastTurn,
  llmCalls,
  memoryNode,
  type NodeRow,
  rowIO,
  summarySentence,
  toNodeRows,
  totalNodeMs,
} from "../graphTurn";
import type { Messages } from "../i18n";
import { BrandIcon } from "./BrandMarks";

export function TurnPanel({ t, turn }: { t: Messages; turn: LastTurn | null }) {
  const [openNode, setOpenNode] = useState<string | null>(null);
  if (!turn) return <p className="io-empty">{t.emptyIO}</p>;
  const rows = toNodeRows(turn.trace);
  const memory = customerMemory(turn.trace);
  const toggle = (node: string) => setOpenNode(openNode === node ? null : node);

  return (
    <section aria-label={t.answerPath} className="turn-panel">
      <p className="turn-summary">{summarySentence(t, turn.route, turn.trace)}</p>
      <p className="turn-meta">{t.graphMeta(rows.length, llmCalls(turn.trace), formatMs(totalNodeMs(rows)))}</p>
      <div className="memory-chips">
        <button type="button" className="memory-chip read" onClick={() => toggle("load_memory")}>
          {t.memConversation}
        </button>
        <button type="button" className={`memory-chip ${memory.kind}`} onClick={() => toggle(memoryNode(memory))}>
          {customerChip(t, memory)}
        </button>
      </div>
      <ol className="node-rows">
        {rows.map((row, index) => (
          <NodeLine
            key={row.node}
            t={t}
            row={row}
            number={index + 1}
            open={openNode === row.node}
            threadId={turn.threadId}
            onToggle={() => toggle(row.node)}
          />
        ))}
      </ol>
      <p className="turn-footer">{t.graphFooter}</p>
    </section>
  );
}

function NodeLine({ t, row, number, open, threadId, onToggle }: {
  t: Messages;
  row: NodeRow;
  number: number;
  open: boolean;
  threadId?: string;
  onToggle: () => void;
}) {
  const io = rowIO(t, row);
  const lines = drawerLines(t, row, threadId);
  return (
    <li className={open ? "open" : undefined}>
      <button type="button" aria-expanded={open} onClick={onToggle}>
        <span className="n">{number}</span>
        <span className="node">{row.node}</span>
        {/* Who did the work: the MongoDB leaf when the step touched a collection, the OpenAI mark when it called the model. */}
        <span className="marks">
          {row.reads.length + row.writes.length > 0 && (
            <span title={t.graphMongo}>
              <BrandIcon brand="mongodb" size={18} />
            </span>
          )}
          {!row.llm && row.reads.length + row.writes.length === 0 && (
            <span title={t.graphBackend}>
              <BrandIcon brand="backend" size={18} />
            </span>
          )}
          {row.llm && (
            <span title={t.graphOpenAI}>
              <BrandIcon brand="openai" size={18} />
            </span>
          )}
        </span>
        <span className="io" title={io.text}>
          {io.verb && <b className={io.verb}>{io.verb === "read" ? t.readVerb : t.writeVerb}</b>}{" "}
          <span className={io.verb ? undefined : "note"}>{io.text}</span>
        </span>
        <span className="ms">{formatMs(row.ms)}</span>
      </button>
      {open && (
        <div className="drawer">
          {lines.map((line, index) => (
            <p key={index} title={line}>
              {line}
            </p>
          ))}
        </div>
      )}
    </li>
  );
}
