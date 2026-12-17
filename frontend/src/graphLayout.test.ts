import { describe, expect, it } from "vitest";
import { differences, DRAWN_EDGES, DRAWN_NODES, END, isWalked, START, walkedEdges } from "./graphLayout";

// As /api/graph served it on main (backend test_graph_structure.py checks the same 14 edges).
const API = {
  nodes: [...DRAWN_NODES],
  edges: DRAWN_EDGES.map(({ source, target, conditional }) => ({ source, target, conditional })),
};

describe("differences", () => {
  it("is empty when the drawing matches the compiled graph", () => {
    expect(differences(API)).toEqual([]);
    expect(DRAWN_EDGES).toHaveLength(14);
    expect(DRAWN_EDGES.filter((edge) => edge.conditional)).toHaveLength(5);
  });
  it("names what the code added and what the drawing still has", () => {
    const changed = {
      nodes: [...API.nodes.filter((node) => node !== "forget"), "escalate"],
      edges: [
        ...API.edges.filter((edge) => edge.target !== "forget" && edge.source !== "forget"),
        { source: "memory_policy", target: "escalate", conditional: true },
      ],
    };
    expect(differences(changed)).toEqual([
      "+ escalate",
      "− forget",
      "+ memory_policy → escalate ◇",
      "− memory_policy → forget ◇",
      `− forget → ${END}`,
    ]);
  });
  it("sees an edge that stopped being conditional", () => {
    const edges = API.edges.map((edge) => (edge.target === "refuse" ? { ...edge, conditional: false } : edge));
    expect(differences({ nodes: API.nodes, edges })).toEqual([
      "+ memory_policy → refuse",
      "− memory_policy → refuse ◇",
    ]);
  });
});

describe("walkedEdges", () => {
  const lit = (path: string[]) =>
    DRAWN_EDGES.filter((edge) => isWalked(walkedEdges(path), edge)).map((edge) => `${edge.source}>${edge.target}`);
  it("lights only the edges this answer walked, not the direct edge on a retrieve answer", () => {
    const path = ["resolve_scope", "load_memory", "route", "memory_policy", "retrieve", "answer"];
    expect(lit(path)).toEqual([
      `${START}>resolve_scope`,
      "resolve_scope>load_memory",
      "load_memory>route",
      "route>memory_policy",
      "memory_policy>retrieve",
      "retrieve>answer",
    ]);
  });
  it("ends refuse and forget in the fixed reply", () => {
    expect(lit(["resolve_scope", "load_memory", "route", "memory_policy", "forget"])).toContain(`forget>${END}`);
  });
  it("lights nothing before the first question", () => {
    expect(lit([])).toEqual([]);
  });
});
