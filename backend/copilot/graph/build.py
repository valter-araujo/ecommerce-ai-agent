"""Graph wiring: nodes, edges and the conditional edge after `route`.

START -> resolve_scope -> load_memory -> route
route -> retrieve -> answer        (policy / product question)
route -> orders_lookup -> answer   (the customer's orders, read-only)
route -> answer                    (conversation or preference)
route -> refuse -> END             (write request or prompt injection)
route -> forget -> END             ("forget my preferences")
answer -> memory_policy -> END
"""

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph

from copilot.graph.nodes import Deps, make_nodes
from copilot.graph.state import CopilotState

NEXT_AFTER_ROUTE = {"retrieve": "retrieve", "orders": "orders_lookup", "direct": "answer",
                    "refuse": "refuse", "forget": "forget"}


def build_graph(deps: Deps, checkpointer: BaseCheckpointSaver):
    nodes = make_nodes(deps)
    graph = StateGraph(CopilotState)
    for name, fn in nodes.items():
        graph.add_node(name, fn)
    graph.add_edge(START, "resolve_scope")
    graph.add_edge("resolve_scope", "load_memory")
    graph.add_edge("load_memory", "route")
    graph.add_conditional_edges("route", lambda state: NEXT_AFTER_ROUTE[state["route"]], list(NEXT_AFTER_ROUTE.values()))
    graph.add_edge("retrieve", "answer")
    graph.add_edge("orders_lookup", "answer")
    graph.add_edge("answer", "memory_policy")
    graph.add_edge("memory_policy", END)
    graph.add_edge("refuse", END)
    graph.add_edge("forget", END)
    return graph.compile(checkpointer=checkpointer)
