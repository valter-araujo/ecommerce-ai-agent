// "See the graph" (projector, support agent only): the graph drawn with this answer's path lit and numbered.
// It reads /api/graph on open and warns in amber if the drawing no longer matches the compiled graph.
import { BrandIcon, LayerMark, MongoLeaf, OpenAIMark } from "./BrandMarks";
import { useEffect, useRef, useState } from "react";
import { api } from "../api";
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
import { collectionMs, formatMs, type LastTurn, type NodeRow, rowIO, stepsTotalMs, toNodeRows } from "../graphTurn";
import type { Messages } from "../i18n";

const IO_LINE_WITH_MS = IO_LINE + 14; // a walked node shows each collection's time under it
const LEAF_ROOM = 18; // the MongoDB leaf before each collection line
const IO_LINE_ANSWER = 52; // verb, collection and time on three short lines

type Check = { kind: "pending" } | { kind: "match"; title: string } | { kind: "differs"; changes: string[] } | { kind: "failed" };

/** "See the graph" (projector) or, small beside one of Mira's answers, "See the path". */
export function GraphButton({ t, turn, small = false }: { t: Messages; turn: LastTurn | null; small?: boolean }) {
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
      {open && <GraphDialog t={t} rows={turn ? toNodeRows(turn.trace) : []} onClose={close} />}
    </>
  );
}

function GraphDialog({ t, rows, onClose }: { t: Messages; rows: NodeRow[]; onClose: () => void }) {
  const closeButton = useRef<HTMLButtonElement>(null);
  const check = useGraphCheck(t);
  useEffect(() => {
    closeButton.current?.focus();
    const closeOnEscape = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [onClose]);

  return (
    <div className="scrim" onClick={onClose}>
      <div role="dialog" aria-modal="true" aria-labelledby="graph-title" className="graph-dialog" onClick={(event) => event.stopPropagation()}>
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
          <GraphDrawing t={t} rows={rows} />
        </div>
        <div className="graph-legend">
          <span>
            <i className="swatch read" /> {t.readVerb}
          </span>
          <span>
            <i className="swatch write" /> {t.writeVerb}
          </span>
          <span>◇ {t.graphConditional}</span>
          <span>
            <BrandIcon brand="frontend" /> {t.graphFrontend}
          </span>
          <span>
            <BrandIcon brand="agent" /> {t.graphAgent}
          </span>
          <span>
            <BrandIcon brand="mongodb" /> {t.graphMongo}
          </span>
          <span>
            <BrandIcon brand="openai" /> {t.graphOpenAI}
          </span>
          <span>
            <BrandIcon brand="backend" /> {t.graphBackend}
          </span>
          <a href="/api/graph" target="_blank" rel="noreferrer" title={check.kind === "match" ? check.title : check.kind === "failed" ? t.graphUnchecked : undefined}>
            {t.graphOpenApi}
          </a>
        </div>
      </div>
    </div>
  );
}

function useGraphCheck(t: Messages): Check {
  const [check, setCheck] = useState<Check>({ kind: "pending" });
  useEffect(() => {
    let current = true;
    api
      .graph()
      .then((graph) => {
        if (!current) return;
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
  return check;
}

function GraphDrawing({ t, rows }: { t: Messages; rows: NodeRow[] }) {
  const path = rows.map((row) => row.node);
  const walked = walkedEdges(path);
  const taken = new Set(path);
  const ended = path.at(-1) === "refuse" || path.at(-1) === "forget";
  return (
    <svg className="graph-drawing" viewBox={VIEW_BOX} role="img" aria-labelledby="graph-alt">
      <title id="graph-alt">{path.join(" → ")}</title>
      <defs>
        <marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">
          <path d="M0,0 L10,5 L0,10 z" className="arrow-head" />
        </marker>
        <marker id="arrow-hot" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto">
          <path d="M0,0 L10,5 L0,10 z" className="arrow-head hot" />
        </marker>
      </defs>
      <Pill box={QUESTION_PILL} height={56} text={t.graphQuestion} lit={path.length > 0} />
      <LayerMark layer="frontend" x={QUESTION_PILL.x + QUESTION_PILL.width / 2 - 11} y={QUESTION_PILL.y - 30} size={22} />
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
      <LayerMark layer="agent" x={DIAMOND.x - 11} y={DIAMOND.y - 44} size={22} />
      <rect className="diamond" x={DIAMOND.x - 11} y={DIAMOND.y - 11} width={22} height={22} transform={`rotate(45 ${DIAMOND.x} ${DIAMOND.y})`} />
      {Object.entries(BOXES).map(([node, box]) => (
        <NodeBox key={node} t={t} node={node} box={box} row={rows.find((row) => row.node === node)} number={path.indexOf(node) + 1} taken={taken.has(node)} />
      ))}
      <Pill box={FIXED_PILL} height={70} text={t.graphFixedReply} lit={ended} />
    </svg>
  );
}

function NodeBox({ t, node, box, row, number, taken }: {
  t: Messages;
  node: string;
  box: Box;
  row?: NodeRow;
  number: number;
  taken: boolean;
}) {
  const io = row ? [...row.reads.map((name) => ["read", name]), ...row.writes.map((name) => ["write", name])] : [];
  const answer = node === "answer";
  const verbOf = (verb: string) => (verb === "read" ? t.readVerb : t.writeVerb);
  // A collection's time goes at the end of its line when it fits, else on a small line under it.
  const inline = io.map(([verb, collection]) => !answer && fitsOnOneLine(`${verbOf(verb)} ${collection}`, box.width));
  const offsets = io.map((_, index) => inline.slice(0, index).reduce((y, fits) => y + (taken && !fits ? IO_LINE_WITH_MS : IO_LINE), 0));
  const ioHeight = io.reduce((y, _, index) => y + (taken && !inline[index] ? IO_LINE_WITH_MS : IO_LINE), 0);
  // A walked step that touched no collection says what it decided («→ orders_lookup», «nada a guardar»).
  // The </> mark already says «a rule decided», so the line only says what it decided.
  const note = taken && row && io.length === 0 && !answer ? rowIO(t, row).text : null;
  const height = answer ? ANSWER_HEIGHT : BOX_HEIGHT + ioHeight + (note ? IO_LINE : 0);
  const llmMs = row?.events.filter((event) => event.op === "llm").reduce((sum, event) => sum + (event.ms ?? 0), 0) ?? 0;
  return (
    <g className={taken ? "node taken" : "node"}>
      <rect x={box.x} y={box.y} width={box.width} height={height} rx={12} />
      <text className="node-name" x={box.x + 16} y={box.y + 35}>
        {node}
      </text>
      {io.map(([verb, collection], index) => {
        const y = box.y + 62 + (answer ? index * IO_LINE_ANSWER : offsets[index]);
        const ms = taken && row ? formatMs(collectionMs(row, verb, collection)) : null;
        return (
          <g key={`${verb}-${collection}`}>
            {/* The answer box is narrow: there the collection goes under the verb, in a smaller type. */}
            <MongoLeaf x={box.x + (answer ? 8 : 14)} y={y - (answer ? 11 : 13)} size={answer ? 12 : 15} />
            <text className={answer ? "node-io narrow" : "node-io"} x={box.x + (answer ? 10 : 16) + (answer ? 12 : LEAF_ROOM)} y={y}>
              <tspan className={verb}>{verbOf(verb)}</tspan>
              {answer ? (
                <tspan x={box.x + 10} dy={15}>
                  {collection}
                </tspan>
              ) : (
                ` ${collection}`
              )}
            </text>
            {ms && inline[index] && (
              <text className="io-ms end" x={box.x + box.width - 14} y={y}>
                {ms}
              </text>
            )}
            {ms && !inline[index] && (
              <text className="io-ms" x={box.x + (answer ? 10 : 16 + LEAF_ROOM)} y={y + (answer ? 30 : 16)}>
                {ms}
              </text>
            )}
          </g>
        );
      })}
      {note && (
        <g>
          {!row?.llm && <LayerMark layer="backend" x={box.x + 14} y={box.y + 50} size={15} />}
          <text className="node-note" x={box.x + 16 + (row?.llm ? 0 : LEAF_ROOM)} y={box.y + 62}>
            {note}
          </text>
        </g>
      )}
      {answer && taken && llmMs > 0 && (
        <text className="io-ms" x={box.x + 12} y={box.y + 62 + io.length * IO_LINE_ANSWER}>
          <tspan className="llm-word">LLM</tspan> {formatMs(llmMs)}
        </text>
      )}
      {taken && row && <MsBadge right={box.x + box.width - 12} y={box.y} text={formatMs(Math.round(row.ms))} />}
      {row?.llm && (
        <g className="llm-badge">
          {/* On the bottom border: the top one carries the step's time. */}
          <rect x={box.x + box.width - 72} y={box.y + height - 12} width={64} height={24} rx={12} />
          <OpenAIMark x={box.x + box.width - 64} y={box.y + height - 7} size={14} />
          <text x={box.x + box.width - 30} y={box.y + height + 5}>
            LLM
          </text>
        </g>
      )}
      {taken && (
        <g className="step-number">
          <circle cx={box.x} cy={box.y} r={14} />
          <text x={box.x} y={box.y + 5}>
            {number}
          </text>
        </g>
      )}
    </g>
  );
}

const MONO_CHAR = 8.4; // JetBrains Mono at 14 px
const MS_ROOM = 8; // " 123 ms" and a margin, in characters

function fitsOnOneLine(text: string, width: number): boolean {
  return (text.length + MS_ROOM) * MONO_CHAR <= width - 32 - LEAF_ROOM;
}


/** The step's own time, small, on the top border of every walked node. */
function MsBadge({ right, y, text }: { right: number; y: number; text: string }) {
  const width = text.length * 8 + 14;
  return (
    <g className="ms-badge">
      <rect x={right - width} y={y - 10} width={width} height={20} rx={10} />
      <text x={right - width / 2} y={y + 4}>
        {text}
      </text>
    </g>
  );
}

function Pill({ box, height, text, lit }: { box: Box; height: number; text: string; lit: boolean }) {
  return (
    <g className={lit ? "pill-end lit" : "pill-end"}>
      <rect x={box.x} y={box.y} width={box.width} height={height} rx={height / 2} />
      <text x={box.x + box.width / 2} y={box.y + height / 2 + 6}>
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
