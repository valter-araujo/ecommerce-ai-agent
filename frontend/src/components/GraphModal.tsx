// "See the graph" (projector, support agent only): the graph drawn with this answer's path lit and numbered.
// It reads /api/graph on open and warns in amber if the drawing no longer matches the compiled graph.
import { BrandIcon, HintedGroup, LayerMark, MongoLeaf, OpenAIMark } from "./BrandMarks";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { Hint, MarkHintContext, type MarkHints } from "./Hint";
import { api, type Retention } from "../api";
import {
  ANSWER_HEIGHT,
  BOX_HEIGHT,
  BOXES,
  type Box,
  IO_LINE,
  DIAMOND,
  differences,
  DRAWN_EDGES,
  FIXED_PILL,
  isWalked,
  QUESTION_PILL,
  VIEW_BOX,
  walkedEdges,
} from "../graphLayout";
import { collectionMs, type EmbeddingCall, embeddingCall, formatMs, type LastTurn, modelName, type NodeRow, RAG_NODE, type RerankCall, rerankCall, rowIO, stepsTotalMs, toNodeRows } from "../graphTurn";
import type { Messages } from "../i18n";

const IO_LINE_WITH_MS = IO_LINE + 13; // a walked node shows each collection's time under it
const LEAF_ROOM = 18; // the MongoDB leaf before each collection line
const IO_RIGHT_PAD = 10; // a collection line stops this far from the box's right border
const MIN_IO_SCALE = 0.78; // a long line («reads short_term_memory») shrinks, never below ~9 px
const IO_LINE_ANSWER = 44; // verb, collection and time on three short lines
// The memory collections show, small at the end of their time line, how long Atlas keeps them (TTL index).
const RETENTION_HINT = { short_term_memory: "memShortHint", agent_memories: "memLongHint" } as const;

/** Where the question came from: the store's screen, or the (simulated) WhatsApp on a phone. */
export type Channel = "store" | "whatsapp";
const CHANNEL_MARK = { store: ["frontend", "graphFrontend"], whatsapp: ["phone", "graphPhone"] } as const;

const LEGEND_MARKS = [
  ["agent", "graphAgent"],
  ["mongodb", "graphMongo"],
  ["openai", "graphOpenAI"],
  ["backend", "graphBackend"],
] as const;

type Check = { kind: "pending" } | { kind: "match"; title: string } | { kind: "differs"; changes: string[] } | { kind: "failed" };

/** "See the graph" (projector) or, small beside one of Mira's answers, "See the path". */
export function GraphButton({ t, turn, small = false, channel = "store" }: { t: Messages; turn: LastTurn | null; small?: boolean; channel?: Channel }) {
  const [open, setOpen] = useState(false);
  const opener = useRef<HTMLButtonElement>(null);
  function close() {
    setOpen(false);
    opener.current?.focus();
  }
  return (
    <>
      <button
        ref={opener}
        type="button"
        className={small ? "graph-button small" : "graph-button"}
        aria-haspopup="dialog"
        aria-expanded={open}
        onClick={() => setOpen(true)}
      >
        <GraphIcon />
        {small ? t.seePath : t.seeGraph}
      </button>
      {open && <GraphDialog t={t} rows={turn ? toNodeRows(turn.trace) : []} channel={channel} onClose={close} />}
    </>
  );
}

interface MarkTip {
  text: string;
  center: number; // x of the mark's center, in the dialog
  top: number;
  below: boolean;
  left: number | null; // null until the tip is measured and kept inside the dialog
}
const TIP_MARGIN = 8;

function GraphDialog({ t, rows, channel, onClose }: { t: Messages; rows: NodeRow[]; channel: Channel; onClose: () => void }) {
  const closeButton = useRef<HTMLButtonElement>(null);
  const { check, retention } = useGraph(t);
  const dialog = useRef<HTMLDivElement>(null);
  const [markHint, setMarkHint] = useState<MarkTip | null>(null);
  const tip = useRef<HTMLSpanElement>(null);
  const markHints: MarkHints = {
    show: (text, mark) => {
      if (!dialog.current) return;
      const box = dialog.current.getBoundingClientRect();
      const at = mark.getBoundingClientRect();
      // The LLM badge sits on the node's bottom border: its hint opens below, off the node.
      const below = mark.closest(".llm-badge") !== null;
      const top = (below ? at.bottom : at.top) - box.top + dialog.current.scrollTop;
      setMarkHint({ text, center: at.left + at.width / 2 - box.left, top, below, left: null });
    },
    hide: () => setMarkHint(null),
  };
  // Centered on the mark, then pulled inside the window so no hint is cut by its edge.
  useLayoutEffect(() => {
    if (!markHint || markHint.left !== null || !tip.current || !dialog.current) return;
    const width = tip.current.offsetWidth;
    const room = dialog.current.clientWidth - width - TIP_MARGIN;
    setMarkHint({ ...markHint, left: Math.max(TIP_MARGIN, Math.min(markHint.center - width / 2, room)) });
  }, [markHint]);
  useEffect(() => {
    closeButton.current?.focus();
    const closeOnEscape = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [onClose]);

  return (
    <div className="scrim" onClick={onClose}>
      <div
        ref={dialog}
        role="dialog"
        aria-modal="true"
        aria-labelledby="graph-title"
        className="graph-dialog"
        onClick={(event) => event.stopPropagation()}
      >
        <div className="graph-head">
          <h2 id="graph-title">{t.graphTitle}</h2>
          {rows.length > 0 && (
            <span className="graph-total" title={t.graphTotalCheck(rows.length)}>
              {t.graphTotal} <b>{formatMs(stepsTotalMs(rows))}</b> <span className="sum-check">= {t.graphSumOf(rows.length)} ✓</span>
            </span>
          )}
          <button ref={closeButton} type="button" className="graph-close" aria-label={t.close} onClick={onClose}>
            ×
          </button>
        </div>
        {check.kind === "differs" && (
          <p className="graph-warning" role="status">
            {t.graphDiverges(check.changes.join(" · "))}
          </p>
        )}
        {/* On a phone the drawing keeps a readable size and scrolls sideways. */}
        <p className="graph-swipe" aria-hidden="true">{t.graphSwipe}</p>
        <div className="graph-scroll">
          <MarkHintContext.Provider value={markHints}>
            <GraphDrawing t={t} rows={rows} retention={retention} channel={channel} />
          </MarkHintContext.Provider>
        </div>
        {markHint && (
          <span
            ref={tip}
            role="tooltip"
            className={markHint.below ? "hint-tip mark-tip below" : "hint-tip mark-tip"}
            style={{ left: markHint.left ?? markHint.center, top: markHint.top, visibility: markHint.left === null ? "hidden" : "visible" }}
          >
            {markHint.text}
          </span>
        )}
        <div className="graph-legend">
          <Hint text={t.markHints.read} align="start">
            <i className="swatch read" /> {t.readVerb}
          </Hint>
          <Hint text={t.markHints.write} align="start">
            <i className="swatch write" /> {t.writeVerb}
          </Hint>
          <Hint text={t.markHints.conditional}>◇ {t.graphConditional}</Hint>
          {[CHANNEL_MARK[channel], ...LEGEND_MARKS].map(([brand, label]) => (
            <Hint key={brand} text={t.markHints[brand]}>
              <BrandIcon brand={brand} /> {t[label]}
            </Hint>
          ))}
          <a href="/api/graph" target="_blank" rel="noreferrer" title={check.kind === "match" ? check.title : check.kind === "failed" ? t.graphUnchecked : undefined}>
            {t.graphOpenApi}
          </a>
        </div>
        <GraphFootnotes t={t} rows={rows} />
      </div>
    </div>
  );
}

/** Where each Voyage AI call runs, one line per call the turn made, matching the asterisks on their boxes. */
function GraphFootnotes({ t, rows }: { t: Messages; rows: NodeRow[] }) {
  const notes = [
    rows.some((row) => rerankCall(row.events)) && t.graphRerankNote,
    rows.some((row) => embeddingCall(row.events)) && t.graphEmbedNote,
  ].filter((note): note is string => Boolean(note));
  if (notes.length === 0) return null;
  return (
    <p className="graph-footnote">
      {notes.map((note) => (
        <span key={note}>{note}</span>
      ))}
    </p>
  );
}

/** /api/graph once per opening: the drawing's check against the code and each memory's retention days. */
function useGraph(t: Messages): { check: Check; retention: Retention } {
  const [check, setCheck] = useState<Check>({ kind: "pending" });
  const [retention, setRetention] = useState<Retention>({});
  useEffect(() => {
    let current = true;
    api
      .graph()
      .then((graph) => {
        if (!current) return;
        setRetention(graph.retention_days ?? {});
        const changes = differences(graph);
        const conditional = graph.edges.filter((edge) => edge.conditional).length;
        const title = t.graphChecked(graph.nodes.length - 2, graph.edges.length, conditional); // without start and end
        setCheck(changes.length > 0 ? { kind: "differs", changes } : { kind: "match", title });
      })
      .catch(() => current && setCheck({ kind: "failed" }));
    return () => {
      current = false;
    };
  }, [t]);
  return { check, retention };
}

function GraphDrawing({ t, rows, retention, channel }: { t: Messages; rows: NodeRow[]; retention: Retention; channel: Channel }) {
  const [origin] = CHANNEL_MARK[channel];
  const path = rows.map((row) => row.node);
  const walked = walkedEdges(path);
  const taken = new Set(path);
  const ended = path.at(-1) === "refuse" || path.at(-1) === "forget";
  return (
    <svg className="graph-drawing" viewBox={VIEW_BOX} role="img" aria-label={path.join(" → ")}>
      <defs>
        <marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">
          <path d="M0,0 L10,5 L0,10 z" className="arrow-head" />
        </marker>
        <marker id="arrow-hot" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto">
          <path d="M0,0 L10,5 L0,10 z" className="arrow-head hot" />
        </marker>
      </defs>
      <Pill box={QUESTION_PILL} height={48} text={t.graphQuestion} lit={path.length > 0} />
      <LayerMark hint={t.markHints[origin]} layer={origin} x={QUESTION_PILL.x + QUESTION_PILL.width / 2 - 11} y={QUESTION_PILL.y - 28} size={20} />
      {DRAWN_EDGES.filter((edge) => edge.path).map((edge) => {
        const hot = isWalked(walked, edge);
        return (
          <g key={`${edge.source}>${edge.target}`} className={hot ? "edge hot" : "edge"}>
            <path d={edge.path} markerEnd={`url(#${hot ? "arrow-hot" : "arrow"})`} />
            {edge.label && (
              <text x={edge.label.x} y={edge.label.y}>
                {edge.label.text}
              </text>
            )}
          </g>
        );
      })}
      <g className={path.length > 4 ? "edge hot" : "edge"}>
        <path d={`M${BOXES.memory_policy.x + BOXES.memory_policy.width},${DIAMOND.y} L${DIAMOND.x - 11},${DIAMOND.y}`} />
      </g>
      <LayerMark hint={t.markHints.agent} layer="agent" x={DIAMOND.x - 11} y={DIAMOND.y - 40} size={20} />
      <rect className="diamond" x={DIAMOND.x - 11} y={DIAMOND.y - 11} width={22} height={22} transform={`rotate(45 ${DIAMOND.x} ${DIAMOND.y})`} />
      {Object.entries(BOXES).map(([node, box]) => (
        <NodeBox
          key={node}
          t={t}
          node={node}
          box={box}
          row={rows.find((row) => row.node === node)}
          number={path.indexOf(node) + 1}
          taken={taken.has(node)}
          retention={retention}
        />
      ))}
      <Pill box={FIXED_PILL} height={56} text={t.graphFixedReply} lit={ended} />
    </svg>
  );
}

function NodeBox({ t, node, box, row, number, taken, retention }: {
  t: Messages;
  node: string;
  box: Box;
  row?: NodeRow;
  number: number;
  taken: boolean;
  retention: Retention;
}) {
  const io = row ? [...row.reads.map((name) => ["read", name]), ...row.writes.map((name) => ["write", name])] : [];
  const answer = node === "answer";
  const verbOf = (verb: string) => (verb === "read" ? t.readVerb : t.writeVerb);
  // A collection's time goes at the end of its line when it fits, else on a small line under it.
  // A memory collection always takes the small line: its retention goes at that line's end.
  const inline = io.map(
    ([verb, collection]) => !answer && !(collection in retention) && fitsOnOneLine(`${verbOf(verb)} ${collection}`, box.width),
  );
  const offsets = io.map((_, index) => inline.slice(0, index).reduce((y, fits) => y + (taken && !fits ? IO_LINE_WITH_MS : IO_LINE), 0));
  const ioHeight = io.reduce((y, _, index) => y + (taken && !inline[index] ? IO_LINE_WITH_MS : IO_LINE), 0);
  // A walked step that touched no collection says what it decided («→ orders_lookup», «nada a guardar»).
  // The </> mark already says «a rule decided», so the line only says what it decided.
  const note = taken && row && io.length === 0 && !answer ? rowIO(t, row).text : null;
  // A step that turned the question into a vector (Voyage AI) hangs a small box under it with the model and time.
  const embedding = taken && row ? embeddingCall(row.events) : null;
  // retrieve's reranker hangs a small box to its left: below it there is orders_lookup, above it the drawing ends.
  const rerank = taken && row ? rerankCall(row.events) : null;
  // A step that ran $vectorSearch (retrieve on the knowledge base, load_memory on agent_memories) wears a small badge.
  const vectorSearch = taken && row ? row.events.some((event) => (event.detail.stage === "$vectorSearch" && event.detail.semantic === "on") || (event.node === RAG_NODE && Array.isArray(event.detail.hits))) : false;
  const height = answer ? ANSWER_HEIGHT : BOX_HEIGHT + ioHeight + (note ? IO_LINE : 0);
  const model = row ? modelName(row.events) : null;
  const llmMs = row?.events.filter((event) => event.op === "llm").reduce((sum, event) => sum + (event.ms ?? 0), 0) ?? 0;
  return (
    <g className={taken ? "node taken" : "node"}>
      <rect x={box.x} y={box.y} width={box.width} height={height} rx={12} />
      {node === RAG_NODE ? (
        <HintedGroup hint={t.ragHint}>
          <text className="node-name" x={box.x + 16} y={box.y + 33}>
            {node}
            <tspan className="rag-tag"> (RAG)</tspan>
          </text>
        </HintedGroup>
      ) : (
        <text className="node-name" x={box.x + 16} y={box.y + 33}>
          {node}
        </text>
      )}
      {io.map(([verb, collection], index) => {
        const y = box.y + 58 + (answer ? index * IO_LINE_ANSWER : offsets[index]);
        const ms = taken && row ? formatMs(collectionMs(row, verb, collection)) : null;
        return (
          <g key={`${verb}-${collection}`}>
            {/* The answer box is narrow: there the collection goes under the verb, in a smaller type. */}
            <MongoLeaf hint={t.markHints.mongodb} x={box.x + (answer ? 8 : 14)} y={y - (answer ? 10 : 12)} size={answer ? 12 : 14} />
            <FitText className={answer ? "node-io narrow" : "node-io"} x={box.x + (answer ? 10 : 16) + (answer ? 12 : LEAF_ROOM)} y={y} right={box.x + box.width - IO_RIGHT_PAD}>
              <tspan className={verb}>{verbOf(verb)}</tspan>
              {answer ? (
                <tspan x={box.x + 10} dy={14}>
                  {collection}
                </tspan>
              ) : (
                ` ${collection}`
              )}
            </FitText>
            {ms && inline[index] && (
              <text className="io-ms end" x={box.x + box.width - 14} y={y}>
                {ms}
              </text>
            )}
            {ms && !inline[index] && (
              <text className="io-ms" x={box.x + (answer ? 10 : 16 + LEAF_ROOM)} y={y + (answer ? 28 : 15)}>
                {ms}
              </text>
            )}
            {taken && <RetentionNote t={t} collection={collection} days={retention[collection]} right={box.x + box.width - 14} y={y + 15} />}
          </g>
        );
      })}
      {note && (
        <g>
          {!row?.llm && <LayerMark hint={t.markHints.backend} layer="backend" x={box.x + 14} y={box.y + 47} size={14} />}
          <text className="node-note" x={box.x + 16 + (row?.llm ? 0 : LEAF_ROOM)} y={box.y + 58}>
            {note}
          </text>
        </g>
      )}
      {vectorSearch && <VectorBadge hint={embedding ? t.markHints.voyage : t.markHints.vectorSearch} right={box.x + box.width - 8} y={box.y + height - 10} />}
      {embedding && <EmbedBox t={t} embedding={embedding} box={box} top={box.y + height} />}
      {rerank && <RerankBox t={t} rerank={rerank} box={box} />}
      {answer && taken && llmMs > 0 && (
        <text className="io-ms" x={box.x + 12} y={box.y + 58 + io.length * IO_LINE_ANSWER}>
          <tspan className="llm-word">LLM</tspan> {formatMs(llmMs)}
          {model && (
            <tspan className="llm-model" x={box.x + 12} dy={15} fontSize={modelFontSize(model, box.width - 24)}>
              {model}
            </tspan>
          )}
        </text>
      )}
      {taken && row && <MsBadge right={box.x + box.width - 12} y={box.y} text={formatMs(Math.round(row.ms))} />}
      {row?.llm && (
        <g className="llm-badge">
          {/* On the bottom border: the top one carries the step's time. */}
          <rect x={box.x + box.width - 62} y={box.y + height - 10} width={54} height={20} rx={10} />
          <OpenAIMark hint={t.markHints.openai} x={box.x + box.width - 55} y={box.y + height - 6} size={12} />
          <text x={box.x + box.width - 26} y={box.y + height + 4}>
            LLM
          </text>
        </g>
      )}
      {taken && (
        <g className="step-number">
          <circle cx={box.x} cy={box.y} r={11} />
          <text x={box.x} y={box.y + 4}>
            {number}
          </text>
        </g>
      )}
    </g>
  );
}

const MONO_CHAR = 7.2; // JetBrains Mono at 12 px
const MS_ROOM = 8; // " 123 ms" and a margin, in characters

function fitsOnOneLine(text: string, width: number): boolean {
  return (text.length + MS_ROOM) * MONO_CHAR <= width - 32 - LEAF_ROOM;
}


/** «7 dias» / «180 dias», tiny at the end of a memory collection's time line; the hint says what it means. */
function RetentionNote({ t, collection, days, right, y }: {
  t: Messages;
  collection: string;
  days?: number;
  right: number;
  y: number;
}) {
  if (days === undefined || !(collection in RETENTION_HINT)) return null;
  return (
    <HintedGroup hint={t[RETENTION_HINT[collection as keyof typeof RETENTION_HINT]]}>
      <text className="io-retention" x={right} y={y}>
        {t.retentionDays(days)}
      </text>
    </HintedGroup>
  );
}

/** The step's own time, small, on the top border of every walked node. */
function MsBadge({ right, y, text }: { right: number; y: number; text: string }) {
  const width = text.length * 6.6 + 12;
  return (
    <g className="ms-badge">
      <rect x={right - width} y={y - 9} width={width} height={18} rx={9} />
      <text x={right - width / 2} y={y + 3.5}>
        {text}
      </text>
    </g>
  );
}

function Pill({ box, height, text, lit }: { box: Box; height: number; text: string; lit: boolean }) {
  return (
    <g className={lit ? "pill-end lit" : "pill-end"}>
      <rect x={box.x} y={box.y} width={box.width} height={height} rx={height / 2} />
      <text x={box.x + box.width / 2} y={box.y + height / 2 + 5}>
        {text}
      </text>
    </g>
  );
}

function GraphIcon() {
  return (
    <svg aria-hidden="true" width="20" height="20" viewBox="0 0 18 18" fill="none" stroke="currentColor" strokeWidth="2">
      <rect x="1" y="7" width="5" height="4" rx="1" />
      <rect x="12" y="2" width="5" height="4" rx="1" />
      <rect x="12" y="12" width="5" height="4" rx="1" />
      <path d="M6 9h3M9 4v10M9 4h3M9 14h3" />
    </svg>
  );
}

/** The answer box is narrow: a long model name («gpt-4o-mini-2024-07-18») shrinks to stay on one line. */
/** A small box of its own under the step, joined by a dashed line: the Voyage AI call is not a LangGraph node.
 *  It carries the MongoDB leaf: the call goes through the MongoDB Atlas model API. The two asterisks point to the note
 *  under the legend: the key has no Geography, so Atlas may serve the call from any cloud and region. */
function EmbedBox({ t, embedding, box, top }: { t: Messages; embedding: EmbeddingCall; box: Box; top: number }) {
  const y = top + 30;
  const x = box.x + 14;
  const width = box.width - 28;
  return (
    <HintedGroup hint={t.markHints.voyage}>
      <g className="embed-box">
        <path className="embed-link" d={`M${box.x + box.width / 2},${top} L${box.x + box.width / 2},${y}`} />
        <rect x={x} y={y} width={width} height={50} rx={10} />
        <MongoLeaf hint={t.markHints.voyage} x={x + 10} y={y + 8} size={14} />
        <text className="embed-title" x={x + 28} y={y + 20}>
          {embedding.provider}**
        </text>
        <text className="io-ms" x={x + 28} y={y + 38}>
          {embedding.model} · {formatMs(embedding.ms)}
        </text>
      </g>
    </HintedGroup>
  );
}

const RERANK_BOX = { width: 170, height: 50, gap: 44, lift: 8 };

/** The $rerank stage of retrieve's pipeline (Voyage AI through Atlas), in a dashed box like the Voyage embedding one,
 *  joined to the step's left side above the arrow that comes in. The green leaf: the call goes through MongoDB Atlas. The asterisk points to the note under the legend:
 *  the reranking model runs in a US region. The hint names the $rerank stage. */
function RerankBox({ t, rerank, box }: { t: Messages; rerank: RerankCall; box: Box }) {
  const x = box.x - RERANK_BOX.gap - RERANK_BOX.width;
  const y = box.y - RERANK_BOX.lift;
  const linkY = y + 16;
  return (
    <HintedGroup hint={t.markHints.rerank}>
      <g className="embed-box">
        <path className="embed-link" d={`M${x + RERANK_BOX.width},${linkY} L${box.x - 6},${linkY}`} />
        <circle className="embed-dot" cx={box.x - 4} cy={linkY} r={1.5} />
        <rect x={x} y={y} width={RERANK_BOX.width} height={RERANK_BOX.height} rx={10} />
        <MongoLeaf hint={t.markHints.rerank} x={x + 10} y={y + 9} size={13} />
        <text className="embed-title" x={x + 26} y={y + 20}>
          {rerank.provider}*
        </text>
        <text className="io-ms" x={x + 12} y={y + 38}>
          {rerank.model} · {formatMs(rerank.ms)}
        </text>
      </g>
    </HintedGroup>
  );
}

/** One line that must stay inside its box: when it is wider (a long collection name, a longer verb in English),
 *  its type shrinks just enough to fit. jsdom cannot measure text, so there the line is left as it is. */
function FitText({ x, y, right, className, children }: { x: number; y: number; right: number; className: string; children: React.ReactNode }) {
  const ref = useRef<SVGTextElement>(null);
  useLayoutEffect(() => {
    const text = ref.current;
    if (!text || typeof text.getComputedTextLength !== "function") return;
    text.style.fontSize = ""; // measure at the size the stylesheet gives
    const width = text.getComputedTextLength();
    const room = right - x;
    if (width <= room) return;
    const size = parseFloat(getComputedStyle(text).fontSize);
    text.style.fontSize = `${Math.max(MIN_IO_SCALE, room / width) * size}px`;
  });
  return (
    <text ref={ref} className={className} x={x} y={y}>
      {children}
    </text>
  );
}

/** On the bottom border, like the LLM badge: this step ran Atlas Vector Search. */
function VectorBadge({ hint, right, y }: { hint: string; right: number; y: number }) {
  const width = 104;
  return (
    <HintedGroup hint={hint}>
      <g className="llm-badge vector-badge">
        <rect x={right - width} y={y} width={width} height={20} rx={10} />
        <text x={right - width / 2} y={y + 14}>
          $vectorSearch
        </text>
      </g>
    </HintedGroup>
  );
}

function modelFontSize(model: string, width: number): number {
  const MONO_CHAR = 0.6; // a monospace glyph is about 0.6 of its font size wide
  return Math.min(11, Math.floor((width / (model.length * MONO_CHAR)) * 10) / 10);
}
