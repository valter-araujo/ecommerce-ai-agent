// One answer read as the graph: one row per node, what the customer's memory got, and a sentence for the audience.
// Projector panel (v4): the trace from /api/chat is the only source; nothing here is invented on the screen.
import type { TraceEvent } from "./api";
import { describe } from "./atlasIO";
import type { Messages } from "./i18n";

/** The retrieval step of RAG: reads knowledge_documents with Vector Search; answer writes from what it found. */
export const RAG_NODE = "retrieve";

/** Written by the API after the graph ends (agent_traces); shown in the footer, not as a node. */
export const SAVE_STEP = "save_trace";

/** The conditional edge after memory_policy (backend/copilot/graph/build.py NEXT_NODE_AFTER_ROUTE). */
export const NEXT_NODE_AFTER_ROUTE: Record<string, string> = {
  retrieve: "retrieve",
  orders: "orders_lookup",
  direct: "answer",
  refuse: "refuse",
  forget: "forget",
};

const MEMORIES = "agent_memories";
const MEMORY_AUDIT = "memory_audit";
const SAVED_OPS = new Set(["create", "supersede"]);
const RECENT_TOPICS = "recent_topics"; // the episodic memory key (backend/copilot/memory/topics.py)
const ROW_IO_CHARS = 24; // past this, the other collections become "+N"

/** What the projector keeps of the last answer: the route and the raw trace. */
export interface LastTurn {
  route: string;
  trace: TraceEvent[];
  threadId?: string;
}

export interface NodeRow {
  node: string;
  llm: boolean; // the node called the model in this answer
  reads: string[];
  writes: string[];
  next: string | null; // route only: the node the conditional edge chose
  ms: number;
  events: TraceEvent[];
}

export type CustomerMemory =
  | { kind: "untouched" }
  | { kind: "topic" } // only the topic of the question was noted (episodic memory)
  | { kind: "saved"; values: string[] }
  | { kind: "rejected"; value: string; reason: string }
  | { kind: "deleted"; count: number; audited: boolean };

export function toNodeRows(trace: TraceEvent[]): NodeRow[] {
  const rows: NodeRow[] = [];
  for (const event of trace) {
    if (event.node === SAVE_STEP) continue;
    let row = rows.at(-1);
    if (row?.node !== event.node) {
      row = { node: event.node, llm: false, reads: [], writes: [], next: null, ms: 0, events: [] };
      rows.push(row);
    }
    addEvent(row, event);
  }
  for (const row of rows) row.ms = nodeMs(row.events);
  return rows;
}

function addEvent(row: NodeRow, event: TraceEvent) {
  row.events.push(event);
  if (event.op === "llm") row.llm = true;
  if (event.collection && event.op === "read") addOnce(row.reads, event.collection);
  if (event.collection && event.op === "write") addOnce(row.writes, event.collection);
  if (event.node === "route" && typeof event.detail.route === "string") {
    row.next = NEXT_NODE_AFTER_ROUTE[event.detail.route] ?? event.detail.route;
  }
}

function addOnce(list: string[], item: string) {
  if (!list.includes(item)) list.push(item);
}

/** The node's wall time when the API sent it, else the sum of its events. */
function nodeMs(events: TraceEvent[]): number {
  return events[0]?.node_ms ?? events.reduce((sum, event) => sum + (event.ms ?? 0), 0);
}

/**
 * The total the graph shows on top: the sum of the step times as shown (whole ms), so anyone adding up
 * the steps on screen gets the same number.
 */
export function stepsTotalMs(rows: NodeRow[]): number {
  return rows.reduce((sum, row) => sum + Math.round(row.ms), 0);
}

/** Time of one collection's reads or writes inside a step (a part of the step's own time). */
export function collectionMs(row: NodeRow, op: string, collection: string): number {
  return row.events
    .filter((event) => event.op === op && event.collection === collection)
    .reduce((sum, event) => sum + (event.ms ?? 0), 0);
}

export function totalNodeMs(rows: NodeRow[]): number {
  return rows.reduce((sum, row) => sum + row.ms, 0);
}

/** The model behind these LLM calls, as the provider answered it (served_model) or, before that, as configured. */
export function modelName(events: TraceEvent[]): string | null {
  const names = events
    .filter((event) => event.op === "llm")
    .map((event) => String(event.detail.served_model ?? event.detail.model ?? ""))
    .filter(Boolean);
  const unique = [...new Set(names)];
  return unique.length > 0 ? unique.join(", ") : null;
}

/** The embedding model a step called (load_memory's semantic recall, Voyage AI through Atlas), or null. */
export interface EmbeddingCall {
  provider: string;
  model: string;
  ms: number; // the question's embedding plus $vectorSearch: part of the step's time
}

export function embeddingCall(events: TraceEvent[]): EmbeddingCall | null {
  const event = events.find((item) => typeof item.detail.embedding_model === "string");
  if (!event) return null;
  return { provider: String(event.detail.embedding_provider ?? ""), model: String(event.detail.embedding_model), ms: event.ms ?? 0 };
}

/** The reranker the knowledge search called (Atlas $rerank, Voyage AI), or null when it did not run. */
export interface RerankCall {
  provider: string;
  model: string;
  ms: number; // the Atlas pipeline: $vectorSearch plus $rerank
}

export function rerankCall(events: TraceEvent[]): RerankCall | null {
  const rerank = events.map((event) => event.detail.rerank as Record<string, unknown> | undefined).find((item) => item?.status === "on");
  if (!rerank) return null;
  return { provider: String(rerank.provider ?? ""), model: String(rerank.model ?? ""), ms: Number(rerank.ms ?? 0) };
}

export function llmCalls(trace: TraceEvent[]): number {
  return trace.filter((event) => event.op === "llm").length;
}

/** What the long-term memory got this turn; a deletion wins over a save, a save over a refusal. */
export function customerMemory(trace: TraceEvent[]): CustomerMemory {
  const writes = trace.filter((event) => event.op === "write");
  const deleted = writes.find((event) => event.node === "forget" && event.collection === MEMORIES);
  if (deleted) {
    const audited = writes.some((event) => event.node === "forget" && event.collection === MEMORY_AUDIT);
    return { kind: "deleted", count: Number(deleted.detail.deleted ?? 0), audited };
  }
  const saved = writes.filter((event) => event.collection === MEMORIES && SAVED_OPS.has(String(event.detail.op)));
  if (saved.length > 0) return { kind: "saved", values: saved.map((event) => String(event.detail.value)) };
  const rejected = writes.find((event) => event.collection === MEMORY_AUDIT && event.detail.op === "reject");
  if (rejected) return { kind: "rejected", value: String(rejected.detail.value), reason: String(rejected.detail.reason) };
  const topic = writes.some((event) => event.collection === MEMORIES && event.detail.type === RECENT_TOPICS);
  return topic ? { kind: "topic" } : { kind: "untouched" };
}

/** The node whose drawer explains the customer chip. */
export function memoryNode(memory: CustomerMemory): string {
  if (memory.kind === "deleted") return "forget";
  return memory.kind === "untouched" ? "load_memory" : "memory_policy";
}

/** The channel of the question as the screen names it ("loja", "WhatsApp simulado"), or null when unknown. */
export function channelName(t: Messages, trace: TraceEvent[]): string | null {
  const scope = trace.find((event) => event.node === "resolve_scope" && typeof event.detail.channel === "string");
  return t.channels[String(scope?.detail.channel)] ?? null;
}

/** The long-term chip. When this turn changed nothing but read topics asked in another channel, it names that
 * channel (omnichannel); what a turn writes comes from its own channel, already on the meta line. */
export function customerChipWithChannel(t: Messages, memory: CustomerMemory, trace: TraceEvent[]): string {
  const chip = customerChip(t, memory);
  const scope = trace.find((event) => event.node === "resolve_scope" && typeof event.detail.channel === "string");
  const read = trace.find((event) => event.node === "load_memory" && Array.isArray(event.detail.topic_channels));
  const others = ((read?.detail.topic_channels ?? []) as string[])
    .filter((channel) => channel !== scope?.detail.channel)
    .map((channel) => t.channels[channel])
    .filter(Boolean);
  return memory.kind === "untouched" && others.length > 0 ? t.memCustomerRecalled(others.join(", ")) : chip;
}

export function customerChip(t: Messages, memory: CustomerMemory): string {
  switch (memory.kind) {
    case "untouched":
      return t.memCustomerUntouched;
    case "topic":
      return t.memCustomerTopic;
    case "saved":
      return `${t.memCustomerSaved(memory.values.join(", "))} · ${t.audited}`;
    case "rejected":
      return `${t.memCustomerRejected(memory.value, rejectReason(t, memory.reason))} · ${t.audited}`;
    case "deleted":
      return memory.audited ? `${t.memCustomerDeleted(memory.count)} · ${t.audited}` : t.memCustomerDeleted(memory.count);
  }
}

/** pii:email -> the "pii" text; reasons come from backend/copilot/memory/policy.py. */
function rejectReason(t: Messages, reason: string): string {
  return t.rejectReasons[reason.split(":")[0]] ?? reason;
}

/** The one or two sentences above the rows: what the answer did, then what the customer's memory got. */
export function summarySentence(t: Messages, route: string, trace: TraceEvent[]): string {
  const memory = customerMemory(trace);
  if (memory.kind === "deleted") return t.summaryForget(memory.count);
  return `${actionSentence(t, route, trace)} ${memorySentence(t, memory)}`;
}

function actionSentence(t: Messages, route: string, trace: TraceEvent[]): string {
  if (route === "refuse") return t.summaryRefuse;
  if (route === "orders") {
    const found = trace.find((event) => event.node === "orders_lookup" && Array.isArray(event.detail.found));
    const ids = (found?.detail.found ?? []) as string[];
    return ids.length > 0 ? t.summaryOrders(ids.join(", ")) : t.summaryOrdersNone;
  }
  if (route === "retrieve") {
    const kept = keptSources(trace);
    return kept > 0 ? t.summaryRetrieve(kept) : t.summaryNotFound;
  }
  return isNewConversation(trace) ? t.summaryDirectNew : t.summaryDirect;
}

/** Nothing earlier to answer from: the question was the thread's only message, or the answer said so
 * (only questions about the conversation came before it). */
const NO_EARLIER_MESSAGES = "no_earlier_messages"; // the answer's fixed reply, backend/copilot/graph/nodes.py

function isNewConversation(trace: TraceEvent[]): boolean {
  const thread = trace.find((event) => event.node === "load_memory" && "thread_messages" in event.detail);
  const nothingEarlier = trace.some((event) => event.node === "answer" && event.detail.reason === NO_EARLIER_MESSAGES);
  return nothingEarlier || Number(thread?.detail.thread_messages) === 1;
}

function keptSources(trace: TraceEvent[]): number {
  const read = trace.find((event) => event.node === "retrieve" && Array.isArray(event.detail.hits));
  return ((read?.detail.hits ?? []) as { kept: boolean }[]).filter((hit) => hit.kept).length;
}

function memorySentence(t: Messages, memory: CustomerMemory): string {
  if (memory.kind === "saved") return t.memorySaved(memory.values.join(", "));
  if (memory.kind === "rejected") return t.memoryRejected(memory.value, rejectReason(t, memory.reason));
  if (memory.kind === "topic") return t.memoryTopic;
  return t.memoryUntouched;
}

export interface RowIO {
  verb: "read" | "write" | null;
  text: string; // collections, "→ node", the model or the decision
}

/** The fourth column of a row: what the node touched in Atlas, or else what it decided. */
export function rowIO(t: Messages, row: NodeRow): RowIO {
  if (row.writes.length > 0) return { verb: "write", text: collections(row.writes) };
  if (row.reads.length > 0) return { verb: "read", text: collections(row.reads) };
  if (row.next) return { verb: null, text: `→ ${row.next}` };
  return { verb: null, text: decisionNote(t, row) };
}

function collections(names: string[]): string {
  const joined = names.join(", ");
  return joined.length <= ROW_IO_CHARS ? joined : `${names[0]} +${names.length - 1}`;
}

function decisionNote(t: Messages, row: NodeRow): string {
  const model = row.events.find((event) => event.op === "llm" && typeof event.detail.model === "string");
  if (row.node === "memory_policy") {
    const reason = String(row.events[0]?.detail.reason ?? "");
    return reason.endsWith("_route") ? t.noExtractOnRoute(reason.replace(/_route$/, "")) : t.nothingToSave;
  }
  if (model) return String(model.detail.model);
  return String(row.events[0]?.detail.reason ?? "");
}

/** The drawer under a clicked row: one line per event, then the details a DBA asks for. */
export function drawerLines(t: Messages, row: NodeRow, threadId?: string): string[] {
  const lines = row.events.map((event) => eventLine(t, event));
  if (row.node === "load_memory" && threadId) lines.push(`thread_id ${threadId}`);
  const search = row.events.find((event) => event.node === "retrieve" && event.detail.filter);
  if (search) lines.push(vectorSearchLine(search.detail));
  return lines;
}

function eventLine(t: Messages, event: TraceEvent): string {
  const verb = { read: t.readVerb, write: t.writeVerb, llm: "LLM", decide: t.decidedVerb }[event.op];
  const target = event.collection ? ` ${event.collection}` : "";
  const detail = describe(event);
  return [`${verb}${target}`, detail, formatMs(event.ms ?? 0)].filter(Boolean).join(" · ");
}

function vectorSearchLine(detail: Record<string, unknown>): string {
  const filter = Object.entries(detail.filter as Record<string, unknown>)
    .map(([key, value]) => `${key}=${Array.isArray(value) ? value.join("|") : value}`)
    .join(", ");
  return `$vectorSearch filter {${filter}} · numCandidates=${detail.numCandidates} · limit=${detail.limit}`;
}

export function formatMs(ms: number): string {
  return ms < 1 ? "<1 ms" : `${Math.round(ms)} ms`;
}
