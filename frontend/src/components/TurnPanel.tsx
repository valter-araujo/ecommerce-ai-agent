// Projector "Atlas I/O" (v4): the last answer as the graph walked it, one row per node.
// Sentence, meta, two memory chips, rows; technical details only in the drawer of a clicked row.
import { useState } from "react";
import {
  channelName,
  customerChipWithChannel,
  customerMemory,
  drawerLines,
  formatMs,
  type LastTurn,
  llmCalls,
  memoryNode,
  RAG_NODE,
  type NodeRow,
  rowIO,
  summarySentence,
  toNodeRows,
  totalNodeMs,
} from "../graphTurn";
import type { Messages } from "../i18n";
import { BrandIcon } from "./BrandMarks";
import { Hint } from "./Hint";

export function TurnPanel({ t, turn }: { t: Messages; turn: LastTurn | null }) {
  const [openNode, setOpenNode] = useState<string | null>(null);
  if (!turn) return <p className="io-empty">{t.emptyIO}</p>;
  const rows = toNodeRows(turn.trace);
  const memory = customerMemory(turn.trace);
  const toggle = (node: string) => setOpenNode(openNode === node ? null : node);
  // The two memories as small tags in the step that read or wrote them (Valter, 19/12: no big boxes).
  const tags: Record<string, MemoryTag[]> = { load_memory: [{ text: t.memConversation, hint: t.memShortHint, kind: "read" }] };
  const longTag = { text: customerChipWithChannel(t, memory, turn.trace), hint: t.memLongHint, kind: memory.kind };
  tags[memoryNode(memory)] = [...(tags[memoryNode(memory)] ?? []), longTag];

  return (
    <section aria-label={t.answerPath} className="turn-panel">
      <p className="turn-summary">{summarySentence(t, turn.route, turn.trace)}</p>
      <p className="turn-meta">{turnMeta(t, turn, rows)}</p>
      <ol className="node-rows">
        {rows.map((row, index) => (
          <NodeLine
            key={row.node}
            t={t}
            row={row}
            number={index + 1}
            open={openNode === row.node}
            threadId={turn.threadId}
            tags={tags[row.node] ?? []}
            onToggle={() => toggle(row.node)}
          />
        ))}
      </ol>
      {/* What the marks of the rows mean, in the words of the «Ver o caminho» legend. */}
      <p className="turn-legend">
        {ROW_MARKS.map(([brand, label]) => (
          <Hint key={brand} text={t.markHints[brand]} focusable={false}>
            <BrandIcon brand={brand} size={14} /> {t[label]}
          </Hint>
        ))}
      </p>
      <p className="turn-footer">{t.graphFooter}</p>
    </section>
  );
}

/** Steps, LLM calls, time and, when known, the channel the question came from. */
function turnMeta(t: Messages, turn: LastTurn, rows: NodeRow[]): string {
  const meta = t.graphMeta(rows.length, llmCalls(turn.trace), formatMs(totalNodeMs(rows)));
  const channel = channelName(t, turn.trace);
  return channel ? `${meta} · ${t.channelMeta(channel)}` : meta;
}

interface MemoryTag {
  text: string;
  hint: string;
  kind: string; // read, or the CustomerMemory kind: its colour
}

function NodeLine({ t, row, number, open, threadId, tags, onToggle }: {
  t: Messages;
  row: NodeRow;
  number: number;
  open: boolean;
  threadId?: string;
  tags: MemoryTag[];
  onToggle: () => void;
}) {
  const io = rowIO(t, row);
  const lines = drawerLines(t, row, threadId);
  const marks = rowMarks(row);
  return (
    <li className={open ? "open" : undefined}>
      <button type="button" aria-expanded={open} onClick={onToggle}>
        <span className="n">{number}</span>
        <span className="node">
          {row.node}
          {row.node === RAG_NODE && (
            <Hint text={t.ragHint} focusable={false}>
              <span className="rag-tag">(RAG)</span>
            </Hint>
          )}
        </span>
        {/* Who did the work: the MongoDB leaf when the step touched a collection, the OpenAI mark when it called the model. */}
        <span className="marks">
          {marks.map((brand) => (
            <Hint key={brand} text={t.markHints[brand]} focusable={false} side="right">
              <BrandIcon brand={brand} size={18} />
            </Hint>
          ))}
        </span>
        <span className="io" title={io.text}>
          {io.verb && <b className={io.verb}>{io.verb === "read" ? t.readVerb : t.writeVerb}</b>}{" "}
          <span className={io.verb ? undefined : "note"}>{io.text}</span>
          {tags.map((tag) => (
            <span key={tag.text} className={`mem-tag ${tag.kind}`} title={tag.hint}>
              {tag.text}
            </span>
          ))}
        </span>
        <span className="ms">{formatMs(row.ms)}</span>
      </button>
      {open && (
        <div className="drawer">
          {/* On a phone there is no hover: the open row says what its marks mean. */}
          {row.node === RAG_NODE && <p className="drawer-hint">{t.ragHint}</p>}
          {marks.map((brand) => (
            <p key={brand} className="drawer-hint">
              <BrandIcon brand={brand} size={14} /> {t.markHints[brand]}
            </p>
          ))}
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

// The legend under the rows, in the order of the «Ver o caminho» legend.
const ROW_MARKS = [
  ["mongodb", "graphMongo"],
  ["openai", "graphOpenAI"],
  ["backend", "graphBackend"],
] as const;

/** Who did the step's work: Atlas when it touched a collection, the model when it called it, else a backend rule. */
function rowMarks(row: NodeRow): ("mongodb" | "openai" | "backend")[] {
  const touchedAtlas = row.reads.length + row.writes.length > 0;
  const marks: ("mongodb" | "openai" | "backend")[] = [];
  if (touchedAtlas) marks.push("mongodb");
  if (row.llm) marks.push("openai");
  if (!touchedAtlas && !row.llm) marks.push("backend");
  return marks;
}
