import { describe, expect, it } from "vitest";
import type { TraceEvent } from "./api";
import {
  channelName,
  customerChip,
  customerChipWithChannel,
  customerMemory,
  embeddingCall,
  drawerLines,
  formatMs,
  llmCalls,
  memoryNode,
  collectionMs,
  rowIO,
  stepsTotalMs,
  summarySentence,
  toNodeRows,
  totalNodeMs,
} from "./graphTurn";
import { MESSAGES } from "./i18n";

const t = MESSAGES["pt-BR"];

const ev = (node: string, op: TraceEvent["op"], collection: string | null, detail = {}, ms = 1, node_ms?: number) =>
  ({ node, op, collection, detail, ms, node_ms }) as TraceEvent;

const START = [
  ev("resolve_scope", "read", "customers", { region: "EU", role: "agent" }, 3, 3),
  ev("load_memory", "read", "short_term_memory", { thread_messages: 1 }, 0, 5),
  ev("load_memory", "read", "agent_memories", { namespace: "myonlineretail/CUS-0001/facts", facts: {} }, 5, 5),
];
const SAVED = ev("save_trace", "write", "agent_traces", { saved: true }, 4);

// a: policy question, answered from the knowledge base, memory untouched
const RETRIEVE = [
  ...START,
  ev("route", "decide", null, { route: "retrieve", reason: "policy_question" }, 0.2, 0.2),
  ev("memory_policy", "decide", null, { extract: false, reason: "no_preference_cue" }, 0.1, 0.1),
  ev(
    "retrieve",
    "read",
    "knowledge_documents",
    {
      filter: { tenantId: "myonlineretail", region: ["EU", "GLOBAL"], locale: "pt-BR" },
      numCandidates: 40,
      limit: 4,
      hits: [{ kept: true }, { kept: true }, { kept: true }, { kept: false }],
    },
    41,
    41,
  ),
  ev("answer", "llm", null, { model: "gpt-4o-mini", tokens: { total_tokens: 784 } }, 912, 912),
  SAVED,
];

// a2: the same question, with its topic noted in the episodic memory
const TOPIC_NOTED = [
  ...RETRIEVE.slice(0, -1),
  ev("memory_policy", "write", "agent_memories", { type: "recent_topics", topic: "returns", op: "topic_update" }, 3, 3),
  SAVED,
];

// b: a preference saved, then an order looked up
const SAVE_AND_ORDER = [
  ...START,
  ev("route", "decide", null, { route: "orders", reason: "order_id" }, 0.2, 0.2),
  ev("memory_policy", "llm", null, { model: "gpt-4o-mini", candidates: 1 }, 400, 418),
  ev("memory_policy", "write", "agent_memories", { type: "contact_channel", value: "whatsapp", op: "supersede" }, 18, 418),
  ev("orders_lookup", "read", "orders", { found: ["ORD-199001"] }, 9, 14),
  ev("orders_lookup", "read", "shipments", { found: 1 }, 5, 14),
  ev("answer", "llm", null, { model: "gpt-4o-mini", tokens: { total_tokens: 900 } }, 948, 948),
  SAVED,
];

// c: "today I prefer email": refused as temporary, only the audit log is written
const REJECTED = [
  ...START,
  ev("route", "decide", null, { route: "direct", reason: "preference" }, 0.2, 0.2),
  ev("memory_policy", "llm", null, { model: "gpt-4o-mini", candidates: 1 }, 388, 395),
  ev("memory_policy", "write", "memory_audit", { type: "contact_channel", value: "email", op: "reject", reason: "temporary_statement" }, 7, 395),
  ev("answer", "llm", null, { model: "gpt-4o-mini", tokens: { total_tokens: 500 } }, 790, 790),
];

// d: "forget my preferences"
const FORGET = [
  ...START,
  ev("route", "decide", null, { route: "forget", reason: "forget_request" }, 0.2, 0.2),
  ev("memory_policy", "decide", null, { extract: false, reason: "forget_route" }, 0.1, 0.1),
  ev("forget", "write", "agent_memories", { deleted: 2 }, 12, 19),
  ev("forget", "write", "memory_audit", { op: "delete", count: 2 }, 7, 19),
];

describe("toNodeRows", () => {
  it("makes one row per node, in the order the graph ran, without the trace save", () => {
    expect(toNodeRows(RETRIEVE).map((row) => row.node)).toEqual([
      "resolve_scope",
      "load_memory",
      "route",
      "memory_policy",
      "retrieve",
      "answer",
    ]);
  });
  it("marks the LLM only on the nodes that called it", () => {
    expect(toNodeRows(SAVE_AND_ORDER).filter((row) => row.llm).map((row) => row.node)).toEqual(["memory_policy", "answer"]);
    expect(toNodeRows(FORGET).some((row) => row.llm)).toBe(false);
  });
  it("uses the node's own time once, not once per event", () => {
    const rows = toNodeRows(SAVE_AND_ORDER);
    expect(rows.find((row) => row.node === "orders_lookup")?.ms).toBe(14);
    expect(totalNodeMs(rows)).toBe(3 + 5 + 0.2 + 418 + 14 + 948);
  });
  it("adds the events when the API sent no node time", () => {
    const [row] = toNodeRows([ev("orders_lookup", "read", "orders", {}, 9), ev("orders_lookup", "read", "shipments", {}, 5)]);
    expect(row.ms).toBe(14);
  });
  it("names the node the conditional edge chose", () => {
    const route = (trace: TraceEvent[]) => toNodeRows(trace).find((row) => row.node === "route")?.next;
    expect([route(RETRIEVE), route(SAVE_AND_ORDER), route(REJECTED)]).toEqual(["retrieve", "orders_lookup", "answer"]);
  });
});

describe("rowIO", () => {
  const io = (trace: TraceEvent[], node: string) => rowIO(t, toNodeRows(trace).find((row) => row.node === node)!);
  it("shows a write before a read, and folds what does not fit the column into +N", () => {
    expect(io(RETRIEVE, "load_memory")).toEqual({ verb: "read", text: "short_term_memory +1" });
    expect(io(SAVE_AND_ORDER, "orders_lookup")).toEqual({ verb: "read", text: "orders, shipments" });
    expect(io(SAVE_AND_ORDER, "memory_policy")).toEqual({ verb: "write", text: "agent_memories" });
    expect(io(FORGET, "forget")).toEqual({ verb: "write", text: "agent_memories +1" });
  });
  it("shows the decision when the node touched nothing in Atlas", () => {
    expect(io(RETRIEVE, "route")).toEqual({ verb: null, text: "→ retrieve" });
    expect(io(RETRIEVE, "memory_policy").text).toBe("nada a guardar");
    expect(io(FORGET, "memory_policy").text).toBe("sem extração (forget)");
    expect(io(RETRIEVE, "answer").text).toBe("gpt-4o-mini");
  });
});

describe("customer memory", () => {
  it("tells a save, a refusal, a deletion and nothing new apart", () => {
    expect(customerMemory(RETRIEVE)).toEqual({ kind: "untouched" });
    expect(customerMemory(SAVE_AND_ORDER)).toEqual({ kind: "saved", values: ["whatsapp"] });
    expect(customerMemory(REJECTED)).toEqual({ kind: "rejected", value: "email", reason: "temporary_statement" });
    expect(customerMemory(FORGET)).toEqual({ kind: "deleted", count: 2, audited: true });
    expect(customerMemory(TOPIC_NOTED)).toEqual({ kind: "topic" });
  });
  it("says when only the topic of the question was noted", () => {
    expect(customerChip(t, customerMemory(TOPIC_NOTED))).toBe("memória longa · 180 dias · assunto anotado");
    expect(summarySentence(t, "retrieve", TOPIC_NOTED)).toBe(
      "Achou 3 trechos da política por significado no MongoDB Atlas. Anotou o assunto na memória do cliente.",
    );
    expect(memoryNode(customerMemory(TOPIC_NOTED))).toBe("memory_policy");
  });
  it("labels the chip and opens the node that explains it", () => {
    expect(customerChip(t, customerMemory(RETRIEVE))).toBe("memória longa · 180 dias · nada novo");
    expect(customerChip(t, customerMemory(SAVE_AND_ORDER))).toBe("memória longa · guardou «whatsapp» · auditado");
    expect(customerChip(t, customerMemory(REJECTED))).toBe("memória longa · não guardou «email»: temporário · auditado");
    expect(customerChip(t, customerMemory(FORGET))).toBe("memória longa · apagou 2 fatos · auditado");
    expect(memoryNode(customerMemory(FORGET))).toBe("forget");
    expect(memoryNode(customerMemory(REJECTED))).toBe("memory_policy");
  });
});

describe("summarySentence", () => {
  it("says what the answer did, then what the customer's memory got", () => {
    expect(summarySentence(t, "retrieve", RETRIEVE)).toBe(
      "Achou 3 trechos da política por significado no MongoDB Atlas. Não mexeu na memória do cliente.",
    );
    expect(summarySentence(t, "orders", SAVE_AND_ORDER)).toBe(
      "Consultou o pedido ORD-199001 só para leitura. Guardou «whatsapp» na memória do cliente.",
    );
    expect(summarySentence(t, "direct", REJECTED)).toBe(
      "Respondeu com a memória do cliente: esta conversa ainda não tinha mensagens anteriores. Não guardou «email» (temporário); a recusa ficou na auditoria.",
    );
    const laterInTheConversation = REJECTED.map((event) =>
      event.node === "load_memory" && "thread_messages" in event.detail ? { ...event, detail: { thread_messages: 3 } } : event,
    );
    expect(summarySentence(t, "direct", laterInTheConversation)).toBe(
      "Respondeu com a memória da conversa e do cliente. Não guardou «email» (temporário); a recusa ficou na auditoria.",
    );
    expect(summarySentence(t, "forget", FORGET)).toContain("Apagou 2 preferências");
  });
  it("says the conversation had nothing earlier when only questions about it came before, in each language", () => {
    const askedTwice = [
      ...REJECTED.map((event) =>
        event.node === "load_memory" && "thread_messages" in event.detail ? { ...event, detail: { thread_messages: 3 } } : event,
      ),
      ev("answer", "decide", null, { reason: "no_earlier_messages" }),
    ];
    expect(summarySentence(MESSAGES.en, "direct", askedTwice)).toContain(
      "Answered from the customer's memory: this conversation had no earlier message.",
    );
    expect(summarySentence(MESSAGES["pt-BR"], "direct", askedTwice)).toContain("esta conversa ainda não tinha mensagens anteriores");
    expect(summarySentence(MESSAGES.es, "direct", askedTwice)).toContain("esta conversación aún no tenía mensajes anteriores");
  });
  it("says so when no source passed the floor", () => {
    const below = [...START, ev("retrieve", "read", "knowledge_documents", { hits: [{ kept: false }] })];
    expect(summarySentence(t, "retrieve", below)).toContain("Nenhuma fonte acima do piso");
  });
  it("speaks the screen's language", () => {
    expect(summarySentence(MESSAGES.en, "refuse", START)).toBe(
      "Refused: the copilot only reads orders and changes nothing. The customer's memory did not change.",
    );
  });
});

describe("drawer and meta", () => {
  it("lists each event, the thread and the vector search filter", () => {
    const rows = toNodeRows(RETRIEVE);
    expect(drawerLines(t, rows[1], "CUS-0001:s1")).toEqual([
      "lê short_term_memory · thread_messages=1 · <1 ms",
      "lê agent_memories · namespace=myonlineretail/CUS-0001/facts · 5 ms",
      "thread_id CUS-0001:s1",
    ]);
    expect(drawerLines(t, rows[4]).at(-1)).toBe(
      "$vectorSearch filter {tenantId=myonlineretail, region=EU|GLOBAL, locale=pt-BR} · numCandidates=40 · limit=4",
    );
  });
  it("counts the model calls and writes sub-millisecond times as <1 ms", () => {
    expect([llmCalls(RETRIEVE), llmCalls(SAVE_AND_ORDER), llmCalls(FORGET)]).toEqual([1, 2, 0]);
    expect(t.graphMeta(6, 0, formatMs(33))).toBe("6 passos · nenhuma chamada ao LLM · 33 ms");
    expect([formatMs(0.2), formatMs(912.4)]).toEqual(["<1 ms", "912 ms"]);
  });
});

describe("stepsTotalMs", () => {
  it("is the sum of the step times as shown on screen", () => {
    const rows = toNodeRows([
      ev("resolve_scope", "read", "customers", {}, 4.4, 4.4),
      ev("route", "decide", null, {}, 0.3, 0.3),
      ev("orders_lookup", "read", "orders", {}, 62.6, 62.6),
      ev("answer", "llm", null, {}, 1511.5, 1511.5),
    ]);
    const shown = rows.map((row) => Math.round(row.ms));

    expect(stepsTotalMs(rows)).toBe(shown.reduce((sum, ms) => sum + ms, 0));
    expect(stepsTotalMs(rows)).toBe(4 + 0 + 63 + 1512);
  });
});

describe("collectionMs", () => {
  it("never adds up to more than the step's own time", () => {
    for (const row of toNodeRows([...START, ev("orders_lookup", "read", "orders", {}, 41, 63), ev("orders_lookup", "read", "shipments", {}, 22, 63)])) {
      const parts = [...row.reads.map((c) => collectionMs(row, "read", c)), ...row.writes.map((c) => collectionMs(row, "write", c))];
      expect(parts.reduce((sum, ms) => sum + ms, 0)).toBeLessThanOrEqual(row.ms);
    }
  });
});

describe("embeddingCall", () => {
  const event = (detail: Record<string, unknown>, ms = 0): TraceEvent => ({ node: "load_memory", op: "read", collection: "agent_memories", detail, ms });

  it("names the model that turned the question into a vector, with the time of that read", () => {
    const recall = event({ stage: "$vectorSearch", embedding_provider: "Voyage AI", embedding_model: "voyage-4" }, 208);
    expect(embeddingCall([event({ facts: {} }, 6), recall])).toEqual({ provider: "Voyage AI", model: "voyage-4", ms: 208 });
  });

  it("is null when the step embedded nothing", () => {
    expect(embeddingCall([event({ stage: "$vectorSearch", semantic: "off: no Voyage key" })])).toBeNull();
  });
});

describe("channel of the question (omnichannel)", () => {
  const from = (channel: string, trace: TraceEvent[]) =>
    trace.map((event) => (event.node === "resolve_scope" ? { ...event, detail: { ...event.detail, channel } } : event));

  it("names the channel in each language, and nothing for unknown or old turns", () => {
    expect(channelName(MESSAGES["pt-BR"], from("whatsapp_sim", RETRIEVE))).toBe("WhatsApp simulado");
    expect(channelName(MESSAGES.en, from("web", RETRIEVE))).toBe("store");
    expect(channelName(MESSAGES.es, from("app", RETRIEVE))).toBe("app");
    expect(channelName(t, from("unknown", RETRIEVE))).toBeNull();
    expect(channelName(t, RETRIEVE)).toBeNull(); // a trace from before 19/12 has no channel
  });
  const reading = (channels: string[], trace: TraceEvent[]) =>
    trace.map((event) =>
      event.node === "load_memory" && "namespace" in event.detail
        ? { ...event, detail: { ...event.detail, topic_channels: channels } }
        : event,
    );
  it("names the channel the remembered topics came from when it is another one", () => {
    const whatsappRecall = from("whatsapp_sim", reading(["web"], RETRIEVE));
    expect(customerChipWithChannel(t, customerMemory(whatsappRecall), whatsappRecall)).toBe(
      "memória longa · 180 dias · lida (loja)",
    );
    expect(customerChipWithChannel(MESSAGES.en, customerMemory(whatsappRecall), whatsappRecall)).toBe(
      "long-term memory · 180 days · read (store)",
    );
    const storeRecall = from("web", reading(["web", "whatsapp_sim"], RETRIEVE));
    expect(customerChipWithChannel(MESSAGES.es, customerMemory(storeRecall), storeRecall)).toBe(
      "memoria a largo plazo · 180 días · leída (WhatsApp simulado)",
    );
  });
  it("adds nothing when the memory came from this same channel: the meta line already says it", () => {
    const sameChannel = from("web", reading(["web"], TOPIC_NOTED));
    expect(customerChipWithChannel(t, customerMemory(sameChannel), sameChannel)).toBe(
      customerChip(t, customerMemory(sameChannel)),
    );
  });
});
