// Turns the trace of one answer into the rows of the "Atlas I/O" panel.
import type { TraceEvent } from "./api";

export interface Step {
  node: string;
  op: string; // READ | WRITE | DECIDE | LLM
  target: string; // collection, "code" or the model provider
  detail: string;
  ms: number;
}

const TARGET_WITHOUT_COLLECTION: Record<string, string> = { decide: "code", llm: "OpenAI" };

export function toSteps(trace: TraceEvent[]): Step[] {
  return trace.map((event) => ({
    node: event.node,
    op: event.op.toUpperCase(),
    target: event.collection ?? TARGET_WITHOUT_COLLECTION[event.op] ?? "",
    detail: describe(event),
    ms: Math.round(event.ms ?? 0),
  }));
}

/** The sum of the rows, so the audience can check it: each event carries its own time (PR 70). */
export function totalMs(steps: Step[]): number {
  return steps.reduce((sum, step) => sum + step.ms, 0);
}

export function describe(event: TraceEvent): string {
  const detail = event.detail;
  if (event.node === "retrieve" && Array.isArray(detail.hits)) {
    const hits = detail.hits as { kept: boolean }[];
    return `$vectorSearch · ${hits.filter((hit) => hit.kept).length} of ${hits.length} kept`;
  }
  if (event.op === "llm" && "candidates" in detail) return `${detail.model} · candidates=${detail.candidates}`;
  if (event.op === "llm" && "tokens" in detail) {
    const tokens = (detail.tokens ?? {}) as { total_tokens?: number; input_tokens?: number; output_tokens?: number };
    const total = tokens.total_tokens ?? (tokens.input_tokens ?? 0) + (tokens.output_tokens ?? 0);
    return `${detail.model} · ${total} tokens`;
  }
  return Object.entries(detail)
    .filter(([, value]) => value !== null && value !== undefined && typeof value !== "object")
    .map(([key, value]) => `${key}=${value}`)
    .join(" · ");
}
