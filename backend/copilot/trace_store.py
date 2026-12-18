"""The agent's trace in Atlas: one document per question in agent_traces (DIF-09).

A trace says what happened in a turn, never what was said: no question or answer
text, and memory facts by type only, without their values. Times are always
recorded (totalMs, llm.ms and the ms of every step), so each answer stays traceable
after the screen is closed. The API writes the trace after the answer is ready; a
failed write is logged and never fails the answer.
"""

import logging
from dataclasses import dataclass
from datetime import datetime, timezone

from pymongo.collection import Collection
from pymongo.errors import PyMongoError

from copilot import db
from copilot.roles import Channel
from copilot.routes import Route
from copilot.tracing import event

log = logging.getLogger("copilot.traces")

SCHEMA_VERSION = 1
SAVE_STEP = "save_trace"
REPLAY_SUFFIX = " (replay)"
TOKENS_PER_PRICE_UNIT = 1_000_000


class Source:
    """Where a trace came from. Charts filter on it so fabricated traffic never mixes with real answers."""

    LIVE = "live"
    REPLAY = "replay"
    SYNTHETIC = "synthetic"


@dataclass(frozen=True)
class Turn:
    """Who asked, as the server session knows it. Never the message text."""

    tenant: str
    customer_id: str
    session_id: str
    role: str
    locale: str
    channel: str = Channel.WEB


@dataclass(frozen=True)
class LlmPrice:
    """US dollars per million tokens, from configuration. The cost is an estimate."""

    input_per_million: float
    output_per_million: float

    def cost_usd(self, input_tokens: int, output_tokens: int) -> float:
        dollars = input_tokens * self.input_per_million + output_tokens * self.output_per_million
        return round(dollars / TOKENS_PER_PRICE_UNIT, 8)


@dataclass(frozen=True)
class Build:
    """What produced the answer: the code version and whether the LLM was live or replayed."""

    commit: str
    source: str
    price: LlmPrice


@dataclass(frozen=True)
class Outcome:
    """The turn as the graph left it. state is None when the graph raised."""

    state: dict | None
    total_ms: float
    error: str | None = None


def trace_document(turn: Turn, outcome: Outcome, build: Build) -> dict:
    state = outcome.state or {}
    steps = [private_step(step) for step in state.get("trace", [])]
    return {
        "schemaVersion": SCHEMA_VERSION,
        "at": datetime.now(timezone.utc),
        "tenant": turn.tenant,
        "customerId": turn.customer_id,
        "region": state.get("customer", {}).get("region"),
        "role": turn.role,
        "locale": turn.locale,
        "channel": turn.channel,
        "sessionId": turn.session_id,
        "route": state.get("route"),
        "routeReason": state.get("route_reason"),
        "notFound": not_found(state),
        "outcome": outcome_of(state, outcome.error),
        "totalMs": outcome.total_ms,
        "llm": llm_summary(steps, build.price),
        "steps": steps,
        "nodes": node_times(state.get("trace", [])),
        "source": build.source,
        "commit": build.commit,
        "error": outcome.error,
    }


def private_step(step: dict) -> dict:
    """A copy of one Atlas I/O step without personal values: facts keep their type, lose their value."""
    detail = dict(step.get("detail", {}))
    if isinstance(detail.get("facts"), dict):
        detail["facts"] = sorted(detail["facts"])
    detail.pop("value", None)
    return {
        "node": step["node"],
        "op": step["op"],
        "collection": step.get("collection"),
        "ms": step.get("ms", 0.0),
        "detail": detail,
    }


def node_times(events: list[dict]) -> list[dict]:
    """One entry per node run, with its wall time. A node with two rows (two reads) counts once,
    so a chart of time per node, or their sum, does not count it twice."""
    nodes = []
    for item in events:
        if nodes and nodes[-1]["node"] == item["node"]:
            continue
        nodes.append({"node": item["node"], "ms": item.get("node_ms", item.get("ms", 0.0))})
    return nodes


def not_found(state: dict) -> bool:
    """No source above the score floor, or no order for this customer."""
    if state.get("route") == Route.RETRIEVE:
        return bool(state.get("no_context"))
    if state.get("route") == Route.ORDERS:
        return not state.get("orders")
    return False


class TurnOutcome:
    """One word per turn, for charts: Atlas Charts bins strings but not booleans."""

    ANSWERED = "answered"
    NOT_FOUND = "not_found"
    REFUSED = "refused"
    FORGOTTEN = "forgotten"
    ERROR = "error"


def outcome_of(state: dict, error: str | None) -> str:
    if error:
        return TurnOutcome.ERROR
    if state.get("route") == Route.REFUSE:
        return TurnOutcome.REFUSED
    if state.get("route") == Route.FORGET:
        return TurnOutcome.FORGOTTEN
    return TurnOutcome.NOT_FOUND if not_found(state) else TurnOutcome.ANSWERED


def llm_summary(steps: list[dict], price: LlmPrice) -> dict:
    """Every LLM call of the turn (answer, routing tie-break, fact extraction): tokens and time summed,
    cost estimated from the tokens each call reports. Zeros when the turn did not call the LLM."""
    calls = [step for step in steps if step["op"] == "llm"]
    model = next((call["detail"]["model"] for call in calls if call["detail"].get("model")), None)
    input_tokens = sum(call["detail"].get("tokens", {}).get("input_tokens", 0) for call in calls)
    output_tokens = sum(call["detail"].get("tokens", {}).get("output_tokens", 0) for call in calls)
    return {
        "model": model.removesuffix(REPLAY_SUFFIX) if model else None,
        "mode": llm_mode(model),
        "calls": len(calls),
        "inputTokens": input_tokens,
        "outputTokens": output_tokens,
        "ms": round(sum(call["detail"].get("llm_ms", call["ms"]) for call in calls), 1),
        "costUsd": price.cost_usd(input_tokens, output_tokens),
    }


def llm_mode(model: str | None) -> str | None:
    if model is None:
        return None
    return Source.REPLAY if model.endswith(REPLAY_SUFFIX) else Source.LIVE


@dataclass(frozen=True)
class SavedTrace:
    trace_id: str | None  # None when the write failed
    step: dict  # the Atlas I/O row of the write itself
    cost_usd: float = 0.0  # estimated LLM cost of the turn, as the trace records it


class TraceStore:
    def __init__(self, collection: Collection):
        self.collection = collection

    def save(self, document: dict) -> SavedTrace:
        """Insert only. A failure is logged and reported as a step, never raised."""
        cost_usd = document["llm"]["costUsd"]
        try:
            trace_id = str(self.collection.insert_one(document).inserted_id)
        except PyMongoError as error:
            log.warning("trace not saved: %s", type(error).__name__)
            return SavedTrace(None, event(SAVE_STEP, "write", db.AGENT_TRACES, {"saved": False}), cost_usd)
        step = event(SAVE_STEP, "write", db.AGENT_TRACES, {"saved": True, "traceId": trace_id})
        return SavedTrace(trace_id, step, cost_usd)
