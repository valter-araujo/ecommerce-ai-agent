const TARGET_WITHOUT_COLLECTION = { decide: "code", llm: "OpenAI" };
export function toSteps(trace) {
    return trace.map((event) => ({
        node: event.node,
        op: event.op.toUpperCase(),
        target: event.collection ?? TARGET_WITHOUT_COLLECTION[event.op] ?? "",
        detail: describe(event),
        ms: Math.round(event.ms ?? 0),
    }));
}
export function totalMs(steps) {
    return steps.reduce((sum, step) => sum + step.ms, 0);
}
function describe(event) {
    const detail = event.detail;
    if (event.node === "retrieve" && Array.isArray(detail.hits)) {
        const hits = detail.hits;
        return `$vectorSearch · ${hits.filter((hit) => hit.kept).length} of ${hits.length} kept`;
    }
    if (event.op === "llm") {
        const tokens = (detail.tokens ?? {});
        const total = tokens.total_tokens ?? (tokens.input_tokens ?? 0) + (tokens.output_tokens ?? 0);
        return `${detail.model} · ${total} tokens`;
    }
    return Object.entries(detail)
        .filter(([, value]) => value !== null && value !== undefined && typeof value !== "object")
        .map(([key, value]) => `${key}=${value}`)
        .join(" · ");
}
