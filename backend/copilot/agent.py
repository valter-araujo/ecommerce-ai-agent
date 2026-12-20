"""The agent: the compiled graph, and one call per conversation turn.

Each turn leaves one trace document in Atlas (copilot.trace_store), also when the graph fails.
"""

import time

from langchain_core.messages import HumanMessage
from langgraph.checkpoint.base import BaseCheckpointSaver
from pymongo import MongoClient

from copilot import db
from copilot.config import Settings
from copilot.graph.build import build_graph
from copilot.graph.nodes import Deps
from copilot.knowledge import DEFAULT_LOCALE
from copilot.memory.checkpointer import build_checkpointer, thread_id
from copilot.memory.long_term import LongTermMemory
from copilot.memory.semantic import memory_embeddings
from copilot.metrics import AgentMetrics
from copilot.replay import LLMMode, build_providers
from copilot.roles import CHANNEL_KEY, Channel, Role
from copilot.trace_store import Build, LlmPrice, Outcome, SavedTrace, Source, TraceStore, Turn, trace_document
from copilot.tracing import elapsed_ms


class Agent:
    def __init__(self, deps: Deps, checkpointer: BaseCheckpointSaver, metrics: AgentMetrics | None = None):
        self.graph = build_graph(deps, checkpointer)
        self.settings = deps.settings
        self.traces = TraceStore(deps.app_db[db.AGENT_TRACES])
        self.metrics = metrics or AgentMetrics()

    @classmethod
    def from_settings(
        cls, settings: Settings, app_client: MongoClient | None = None, metrics: AgentMetrics | None = None
    ) -> "Agent":
        """The real stack: one Atlas client per database user, the LLM and the embeddings provider
        (or their replay recording, when LLM_MODE=replay).

        Pass the process's copilot_app client to share its connection pool instead of opening a second one,
        and the process's metrics so /metrics counts the answers.
        """
        app_client = app_client or db.connect(settings, settings.app_user)
        retail_client = db.connect(settings, settings.retail_user)
        app_db = app_client[settings.mongodb_db]
        llm, embed_query = build_providers(settings)
        deps = Deps(
            settings=settings,
            llm=llm,
            embed_query=embed_query,
            app_db=app_db,
            retail_db=retail_client[settings.mongodb_db],
            memory=LongTermMemory(app_db, memory_embeddings(settings), settings.memory_embedding_dimensions),
        )
        return cls(deps, build_checkpointer(app_client, settings), metrics)

    def ask(
        self,
        customer_id: str,
        session_id: str,
        text: str,
        locale: str = DEFAULT_LOCALE,
        role: str = Role.CUSTOMER,
        visitor_id: str | None = None,
        channel: str = Channel.WEB,
    ) -> dict:
        """One turn. Channel-independent: the web API and the WhatsApp channel call it.

        visitor_id keeps one visitor's long-term facts apart; None uses the customer's own facts
        (the projector, the smoke test and the replay rehearsal).
        """
        configurable = {
            "thread_id": thread_id(customer_id, session_id),
            "customer_id": customer_id,
            "role": role,
            "visitor_id": visitor_id,
            "channel": channel,
        }
        config = {"configurable": configurable}
        turn = Turn(self.settings.tenant_id, customer_id, session_id, role, locale, channel)
        started = time.perf_counter()
        try:
            question = HumanMessage(
                text, additional_kwargs={CHANNEL_KEY: channel}
            )  # kept in the thread: where it was asked
            state = self.graph.invoke({"messages": [question], "locale": locale}, config)
        except Exception as error:
            self.save_trace(turn, Outcome(None, elapsed_ms(started), error=type(error).__name__))
            raise
        saved = self.save_trace(turn, Outcome(state, elapsed_ms(started)))
        return {
            "reply": state["reply"],
            "route": state["route"],
            "role": state["role"],
            "route_reason": state["route_reason"],
            "facts": state.get("facts", {}),
            "trace": state["trace"] + [saved.step],
            "trace_id": saved.trace_id,
            "cost_usd": saved.cost_usd,
            "thread_id": config["configurable"]["thread_id"],
        }

    def save_trace(self, turn: Turn, outcome: Outcome) -> SavedTrace:
        """One document per question in agent_traces, also counted in /metrics (the same numbers in both).
        The write's own time is shown as its Atlas I/O row."""
        document = trace_document(turn, outcome, self.build())
        self.metrics.record_turn(document)
        started = time.perf_counter()
        saved = self.traces.save(document)
        saved.step["ms"] = elapsed_ms(started)
        return saved

    def build(self) -> Build:
        source = Source.REPLAY if self.settings.llm_mode == LLMMode.REPLAY else Source.LIVE
        price = LlmPrice(self.settings.llm_price_input_usd_per_million, self.settings.llm_price_output_usd_per_million)
        return Build(commit=self.settings.app_version, source=source, price=price)

    def mermaid(self) -> str:
        return self.graph.get_graph().draw_mermaid()

    def structure(self) -> dict:
        """The compiled graph as data, so the screen can check its drawing against the code."""
        return graph_structure(self.graph)


def graph_structure(compiled) -> dict:
    """Node names and edges (conditional ones flagged) of a compiled LangGraph, start and end included."""
    drawable = compiled.get_graph()
    return {
        "nodes": list(drawable.nodes),
        "edges": [
            {"source": edge.source, "target": edge.target, "conditional": edge.conditional} for edge in drawable.edges
        ],
    }
