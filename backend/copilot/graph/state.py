"""State that flows through the graph and is saved by the checkpointer each step."""

from typing import Annotated, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages


class CopilotState(TypedDict, total=False):
    messages: Annotated[list[AnyMessage], add_messages]  # conversation (short-term memory)
    customer: dict  # resolved by the server from the session, never by the LLM
    role: str  # copilot.roles.Role, from the server session: picks the answer voice only
    channel: str  # copilot.roles.Channel of this question, from the server session
    locale: str  # language chosen on the screen (en, pt-BR, es); picks the knowledge language
    facts: dict  # long-term facts loaded for this customer: {type: value}
    topics: list[dict]  # recent topics of this customer (episodic, copilot.memory.topics), newest first
    saved_now: dict  # facts created or changed in this turn, for the answer to confirm: {type: value}
    route: str  # one of copilot.routes.Route
    route_reason: str
    context: list[dict]  # knowledge chunks above the score floor
    orders: list[dict]  # orders read with the read-only user
    no_context: bool  # retrieval found nothing relevant
    reply: str  # final answer of this turn
    trace: list[dict]  # Atlas I/O events of this turn
