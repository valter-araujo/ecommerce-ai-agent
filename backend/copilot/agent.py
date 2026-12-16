"""Builds the agent once per process with real clients, and runs one turn."""

from langchain_core.messages import HumanMessage

from copilot import db
from copilot.config import Settings
from copilot.embeddings import embed_texts
from copilot.graph.build import build_graph
from copilot.graph.nodes import Deps
from copilot.llm import CopilotLLM
from copilot.memory.checkpointer import build_checkpointer, thread_id
from copilot.memory.long_term import LongTermMemory


class Agent:
    def __init__(self, settings: Settings, deps: Deps | None = None, checkpointer=None):
        if deps is None:
            app_client = db.connect(settings.mongodb_uri, "app")
            orders_client = db.connect(settings.mongodb_uri_orders_ro, "orders_ro")
            app_db = app_client[settings.mongodb_db]
            deps = Deps(settings=settings, llm=CopilotLLM(settings),
                        embed_query=lambda text: embed_texts(settings, [text])[0],
                        app_db=app_db, orders_db=orders_client[settings.mongodb_db],
                        memory=LongTermMemory(app_db))
            checkpointer = build_checkpointer(app_client, settings)
        self.graph = build_graph(deps, checkpointer)

    def ask(self, customer_id: str, session_id: str, text: str) -> dict:
        config = {"configurable": {"thread_id": thread_id(customer_id, session_id), "customer_id": customer_id}}
        state = self.graph.invoke({"messages": [HumanMessage(text)]}, config)
        return {"reply": state["reply"], "route": state["route"], "route_reason": state["route_reason"],
                "facts": state.get("facts", {}), "trace": state["trace"], "thread_id": config["configurable"]["thread_id"]}

    def mermaid(self) -> str:
        return self.graph.get_graph().draw_mermaid()
