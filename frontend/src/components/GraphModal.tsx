// "See the graph" (projector, support agent only): the graph drawn with this answer's path lit and numbered.
// It reads /api/graph on open and warns in amber if the drawing no longer matches the compiled graph.
import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import {
  ANSWER_HEIGHT,
  BOXES,
  type Box,
  boxHeight,
  DIAMOND,
  differences,
  DRAWN_EDGES,
  FIXED_PILL,
  isWalked,
  QUESTION_PILL,
  VIEW_BOX,
  walkedEdges,
} from "../graphLayout";
import { type LastTurn, type NodeRow, toNodeRows } from "../graphTurn";
import type { Messages } from "../i18n";

type Check = { kind: "pending" } | { kind: "match"; title: string } | { kind: "differs"; changes: string[] } | { kind: "failed" };

export function GraphButton({ t, turn }: { t: Messages; turn: LastTurn | null }) {
  const [open, setOpen] = useState(false);
  const opener = useRef<HTMLButtonElement>(null);
  function close() {
    setOpen(false);
    opener.current?.focus();
  }
  return (
    <>
      <button ref={opener} type="button" className="graph-button" aria-haspopup="dialog" aria-expanded={open} onClick={() => setOpen(true)}>
        <GraphIcon />
        {t.seeGraph}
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
          <button ref={closeButton} type="button" className="graph-close" aria-label={t.close} onClick={onClose}>
            ×
          </button>
        </div>
        {check.kind === "differs" && (
          <p className="graph-warning" role="status">
            {t.graphDiverges(check.changes.join(" · "))}
          </p>
        )}
        <GraphDrawing t={t} rows={rows} />
        <div className="graph-legend">
          <span>
            <i className="swatch read" /> {t.readVerb}
          </span>
          <span>
            <i className="swatch write" /> {t.writeVerb}
          </span>
          <span>◇ {t.graphConditional}</span>
          {check.kind === "failed" && <span className="graph-unchecked">{t.graphUnchecked}</span>}
          <a href="/api/graph" target="_blank" rel="noreferrer" title={check.kind === "match" ? check.title : undefined}>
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
  const height = node === "answer" ? ANSWER_HEIGHT : boxHeight(io.length);
  return (
    <g className={taken ? "node taken" : "node"}>
      <rect x={box.x} y={box.y} width={box.width} height={height} rx={12} />
      <text className="node-name" x={box.x + 16} y={box.y + 35}>
        {node}
      </text>
      {io.map(([verb, collection], index) => (
        <text key={`${verb}-${collection}`} className="node-io" x={box.x + 16} y={box.y + 62 + index * 24}>
          <tspan className={verb}>{verb === "read" ? t.readVerb : t.writeVerb}</tspan> {collection}
        </text>
      ))}
      {row?.llm && (
        <g className="llm-badge">
          <rect x={box.x + box.width - 56} y={box.y - 12} width={48} height={24} rx={12} />
          <text x={box.x + box.width - 32} y={box.y + 5}>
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
