import { describe, expect, it } from "vitest";
import { toSteps, totalMs } from "./atlasIO";

describe("toSteps", () => {
  it("labels decisions as code and summarizes retrieval", () => {
    const steps = toSteps([
      { node: "route", op: "decide", collection: null, detail: { route: "refuse", reason: "write_request" }, ms: 0.4 },
      {
        node: "retrieve",
        op: "read",
        collection: "knowledge_documents",
        detail: { hits: [{ kept: true }, { kept: false }] },
        ms: 240.2,
      },
    ]);
    expect(steps[0]).toMatchObject({ op: "DECIDE", target: "code", detail: "route=refuse · reason=write_request" });
    expect(steps[1].detail).toBe("$vectorSearch · 1 of 2 kept");
    expect(totalMs(steps)).toBe(240);
  });
});

describe("llm step", () => {
  it("adds input and output tokens when the provider gives no total", () => {
    const [step] = toSteps([
      { node: "answer", op: "llm", collection: null, detail: { model: "m", tokens: { input_tokens: 3, output_tokens: 4 } }, ms: 1 },
    ]);
    expect(step.detail).toBe("m · 7 tokens");
  });
  it("totals the rows, each with its own time, so the header matches what the audience adds up", () => {
    const steps = toSteps([
      { node: "load_memory", op: "read", collection: "short_term_memory", detail: {}, ms: 0, node_ms: 6.9 },
      { node: "load_memory", op: "read", collection: "agent_memories", detail: {}, ms: 6.4, node_ms: 6.9 },
      { node: "orders_lookup", op: "read", collection: "orders", detail: {}, ms: 11, node_ms: 20 },
      { node: "orders_lookup", op: "read", collection: "shipments", detail: {}, ms: 9, node_ms: 20 },
    ]);
    expect(totalMs(steps)).toBe(steps.reduce((sum, step) => sum + step.ms, 0));
    expect(totalMs(steps)).toBe(26);
  });
  it("describes every kind of model call: answer, fact proposal and route tie-break", () => {
    const steps = toSteps([
      { node: "memory_policy", op: "llm", collection: null, detail: { model: "gpt-4o-mini", candidates: 1 }, ms: 900 },
      { node: "route", op: "llm", collection: null, detail: { route: "direct", reason: "llm_tie_break" }, ms: 300 },
    ]);
    expect(steps.map((step) => [step.op, step.target, step.detail])).toEqual([
      ["LLM", "OpenAI", "gpt-4o-mini · candidates=1"],
      ["LLM", "OpenAI", "route=direct · reason=llm_tie_break"],
    ]);
  });
});
