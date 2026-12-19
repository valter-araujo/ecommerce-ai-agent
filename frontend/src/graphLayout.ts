// The fixed drawing of the graph in "See the graph", and its check against /api/graph.
// The drawing is hand-placed for the projector; the code is the truth, so any difference is shown in amber.
import type { GraphEdge, GraphStructure } from "./api";

export const START = "__start__";
export const END = "__end__";

export const BOX_WIDTH = 186;
export const BRANCH_WIDTH = 200;
export const BOX_HEIGHT = 56;
export const IO_LINE = 20;

export interface Box {
  x: number;
  y: number;
  width: number;
}

const MAIN_Y = 210;
const BRANCH_X = 1036;
// answer starts level with orders_lookup and ends under the «direct» line: no taller than its three ways in.
const ANSWER: Box = { x: 1252, y: 120, width: 126 };
export const ANSWER_HEIGHT = 172;
export const DIAMOND = { x: 982, y: MAIN_Y + BOX_HEIGHT / 2 };
export const QUESTION_PILL: Box = { x: 0, y: MAIN_Y, width: 120 };
/** The pill that closes refuse and forget: a fixed reply, no model. */
export const FIXED_PILL: Box = { x: ANSWER.x, y: 380, width: ANSWER.width };
export const VIEW_BOX = "0 0 1380 550";

export const BOXES: Record<string, Box> = {
  resolve_scope: { x: 150, y: MAIN_Y, width: BOX_WIDTH },
  load_memory: { x: 356, y: MAIN_Y, width: BOX_WIDTH },
  route: { x: 562, y: MAIN_Y, width: BOX_WIDTH },
  memory_policy: { x: 768, y: MAIN_Y, width: BOX_WIDTH },
  retrieve: { x: BRANCH_X, y: 30, width: BRANCH_WIDTH },
  orders_lookup: { x: BRANCH_X, y: 140, width: BRANCH_WIDTH },
  refuse: { x: BRANCH_X, y: 340, width: BRANCH_WIDTH },
  forget: { x: BRANCH_X, y: 430, width: BRANCH_WIDTH },
  answer: ANSWER,
};

export interface DrawnEdge extends GraphEdge {
  path: string;
  label?: { text: string; x: number; y: number };
}

const mid = (box: Box) => box.y + BOX_HEIGHT / 2;
const right = (box: Box) => box.x + box.width;
const straight = (from: Box, to: Box) => `M${right(from)},${mid(from)} L${to.x - 3},${mid(to)}`;
const DIRECT_Y = 272;

function fromDiamond(targetY: number, targetX: number): string {
  const x = DIAMOND.x + 11;
  return `M${x},${DIAMOND.y} C${x + 13},${DIAMOND.y} ${x + 13},${targetY} ${x + 29},${targetY} L${targetX - 3},${targetY}`;
}

function intoAnswer(from: Box, answerY: number): string {
  return `M${right(from)},${mid(from)} C${right(from) + 10},${mid(from)} ${ANSWER.x - 10},${answerY} ${ANSWER.x - 3},${answerY}`;
}

function intoFixedReply(from: Box, pillY: number): string {
  return `M${right(from)},${mid(from)} C${right(from) + 16},${mid(from)} ${FIXED_PILL.x - 20},${pillY} ${FIXED_PILL.x - 3},${pillY}`;
}

const { resolve_scope, load_memory, route, memory_policy, retrieve, orders_lookup, refuse, forget, answer } = BOXES;

/** The 14 edges of the compiled graph, each with where it is drawn. answer -> END has no line: the box is the end. */
export const DRAWN_EDGES: DrawnEdge[] = [
  { source: START, target: "resolve_scope", conditional: false, path: straight(QUESTION_PILL, resolve_scope) },
  { source: "resolve_scope", target: "load_memory", conditional: false, path: straight(resolve_scope, load_memory) },
  { source: "load_memory", target: "route", conditional: false, path: straight(load_memory, route) },
  { source: "route", target: "memory_policy", conditional: false, path: straight(route, memory_policy) },
  { source: "memory_policy", target: "retrieve", conditional: true, path: fromDiamond(mid(retrieve), retrieve.x) },
  { source: "memory_policy", target: "orders_lookup", conditional: true, path: fromDiamond(mid(orders_lookup), orders_lookup.x) },
  {
    source: "memory_policy",
    target: "answer",
    conditional: true,
    path: fromDiamond(DIRECT_Y, answer.x),
    // Under its line: a walked orders_lookup grows down and would hide a label above it.
    label: { text: "direct", x: BRANCH_X + 70, y: DIRECT_Y + 15 },
  },
  { source: "memory_policy", target: "refuse", conditional: true, path: fromDiamond(mid(refuse), refuse.x) },
  { source: "memory_policy", target: "forget", conditional: true, path: fromDiamond(mid(forget), forget.x) },
  { source: "retrieve", target: "answer", conditional: false, path: intoAnswer(retrieve, ANSWER.y + 30) },
  { source: "orders_lookup", target: "answer", conditional: false, path: `M${right(orders_lookup)},168 L${answer.x - 3},168` },
  { source: "answer", target: END, conditional: false, path: "" },
  { source: "refuse", target: END, conditional: false, path: intoFixedReply(refuse, FIXED_PILL.y + 20) },
  { source: "forget", target: END, conditional: false, path: intoFixedReply(forget, FIXED_PILL.y + 50) },
];

export const DRAWN_NODES = [START, ...Object.keys(BOXES), END];

const edgeKey = (edge: GraphEdge) => `${edge.source} → ${edge.target}${edge.conditional ? " ◇" : ""}`;

/** What the drawing has that the code lacks, and the other way round; empty when they match. */
export function differences(api: Pick<GraphStructure, "nodes" | "edges">): string[] {
  const drawnEdges = DRAWN_EDGES.map(edgeKey);
  const apiEdges = api.edges.map(edgeKey);
  return [
    ...missing(api.nodes, DRAWN_NODES).map((node) => `+ ${node}`),
    ...missing(DRAWN_NODES, api.nodes).map((node) => `− ${node}`),
    ...missing(apiEdges, drawnEdges).map((edge) => `+ ${edge}`),
    ...missing(drawnEdges, apiEdges).map((edge) => `− ${edge}`),
  ];
}

function missing(from: string[], inside: string[]): string[] {
  return from.filter((item) => !inside.includes(item));
}

/** An edge is lit only when this answer walked it: the target came right after the source. */
export function walkedEdges(path: string[]): Set<string> {
  const walked = new Set<string>();
  const full = [START, ...path];
  for (let index = 1; index < full.length; index++) walked.add(`${full[index - 1]}>${full[index]}`);
  const last = path.at(-1);
  if (last === "refuse" || last === "forget") walked.add(`${last}>${END}`);
  return walked;
}

export const isWalked = (walked: Set<string>, edge: GraphEdge) => walked.has(`${edge.source}>${edge.target}`);

export function boxHeight(ioLines: number): number {
  return BOX_HEIGHT + ioLines * IO_LINE;
}
