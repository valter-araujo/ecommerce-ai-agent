"""/api/graph also serves the graph as data: the screen compares it with its drawing."""

from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver

from copilot import api
from copilot.agent import graph_structure
from copilot.config import Settings
from copilot.graph.build import NEXT_NODE_AFTER_ROUTE, build_graph
from copilot.graph.nodes import CopilotNodes, Deps
from tests.test_api import unreachable_atlas

NODES = CopilotNodes.NAMES


def compiled_graph():
    deps = Deps(settings=Settings(_env_file=None), llm=None, embed_query=None, app_db=None, retail_db=None, memory=None)
    return build_graph(deps, InMemorySaver())


def test_structure_lists_every_node_with_start_and_end():
    assert set(graph_structure(compiled_graph())["nodes"]) == {"__start__", "__end__", *NODES}


def test_only_the_edges_after_memory_policy_are_conditional():
    edges = graph_structure(compiled_graph())["edges"]
    conditional = {edge["target"] for edge in edges if edge["conditional"]}
    assert conditional == set(NEXT_NODE_AFTER_ROUTE.values())
    assert {edge["source"] for edge in edges if edge["conditional"]} == {"memory_policy"}
    assert {"source": "route", "target": "memory_policy", "conditional": False} in edges
    assert len(edges) == 14


class GraphAgent:
    def mermaid(self) -> str:
        return "graph TD;"

    def structure(self) -> dict:
        return {"nodes": ["a"], "edges": [{"source": "a", "target": "b", "conditional": False}]}


def test_api_graph_returns_mermaid_nodes_and_edges(monkeypatch):
    monkeypatch.setattr(api.db, "connect", unreachable_atlas)
    with TestClient(api.app) as client:
        api.app.state.agent = GraphAgent()
        body = client.get("/api/graph").json()
    retention = {"short_term_memory": 7, "agent_memories": 180}
    assert body == {"mermaid": "graph TD;", **GraphAgent().structure(), "retention_days": retention}
