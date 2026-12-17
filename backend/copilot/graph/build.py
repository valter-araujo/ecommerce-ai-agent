"""Graph wiring: nodes, edges and the conditional edge after `route`.

START -> resolve_scope -> load_memory -> route -> memory_policy
memory_policy -> retrieve -> answer        (policy / product question)
memory_policy -> orders_lookup -> answer   (the customer's orders, read-only)
memory_policy -> answer                    (conversation or preference)
memory_policy -> refuse -> END             (write request or prompt injection)
memory_policy -> forget -> END             ("forget my preferences")
answer -> END

memory_policy runs before the answer so the answer can confirm a preference
saved in the same turn; it extracts nothing on the refuse and forget routes.
"""

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph

from copilot.graph.nodes import CopilotNodes, Deps
from copilot.graph.state import CopilotState
from copilot.routes import Route

NEXT_NODE_AFTER_ROUTE = {
    Route.RETRIEVE: "retrieve",
    Route.ORDERS: "orders_lookup",
    Route.DIRECT: "answer",
    Route.REFUSE: "refuse",
    Route.FORGET: "forget",
}


def build_graph(deps: Deps, checkpointer: BaseCheckpointSaver):
    graph = StateGraph(CopilotState)
    for name, node in CopilotNodes(deps).by_name().items():
        graph.add_node(name, node)
    graph.add_edge(START, "resolve_scope")
    graph.add_edge("resolve_scope", "load_memory")
    graph.add_edge("load_memory", "route")
    graph.add_edge("route", "memory_policy")
    graph.add_conditional_edges("memory_policy", next_node_after_route, list(NEXT_NODE_AFTER_ROUTE.values()))
    graph.add_edge("retrieve", "answer")
    graph.add_edge("orders_lookup", "answer")
    graph.add_edge("answer", END)
    graph.add_edge("refuse", END)
    graph.add_edge("forget", END)
    return graph.compile(checkpointer=checkpointer)


def next_node_after_route(state: CopilotState) -> str:
    return NEXT_NODE_AFTER_ROUTE[state["route"]]
