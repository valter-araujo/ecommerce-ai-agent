"""agent_traces documents: times always present, no personal values, a failed write never fails the answer."""

from pymongo.errors import AutoReconnect

from copilot import db
from copilot.roles import Channel
from copilot.routes import Route
from copilot.trace_store import Build, LlmPrice, Outcome, Source, TraceStore, Turn, trace_document

TURN = Turn(tenant="myonlineretail", customer_id="CUS-0020", session_id="s1", role="customer", locale="pt-BR")
PRICE = LlmPrice(input_per_million=0.15, output_per_million=0.60)
BUILD = Build(commit="abc1234", source=Source.LIVE, price=PRICE)


def answered_state(**changes) -> dict:
    state = {
        "customer": {"_id": "CUS-0020", "region": "LATAM"},
        "route": Route.RETRIEVE,
        "route_reason": "policy_keyword",
        "no_context": False,
        "orders": [],
        "reply": "Você pode devolver em 30 dias [1].",
        "messages": ["Posso devolver meu casaco?"],
        "trace": [
            {
                "node": "load_memory",
                "op": "read",
                "collection": db.MEMORIES,
                "ms": 4.2,
                "detail": {"facts": {"contact_channel": "whatsapp"}},
            },
            {
                "node": "memory_policy",
                "op": "write",
                "collection": db.MEMORIES,
                "ms": 9.0,
                "detail": {"type": "contact_channel", "value": "whatsapp", "op": "create"},
            },
            {
                "node": "answer",
                "op": "llm",
                "collection": None,
                "ms": 812.5,
                "detail": {
                    "model": "gpt-4o-mini",
                    "tokens": {"input_tokens": 1000, "output_tokens": 100},
                    "llm_ms": 800.1,
                },
            },
        ],
    }
    return {**state, **changes}


def document(state: dict | None = None, error: str | None = None) -> dict:
    return trace_document(TURN, Outcome(state, total_ms=930.0, error=error), BUILD)


def test_the_channel_of_the_turn_is_recorded():
    simulated = Turn("myonlineretail", "CUS-0020", "s1", "customer", "pt-BR", Channel.WHATSAPP_SIM)
    assert trace_document(TURN, Outcome(answered_state(), 900), BUILD)["channel"] == Channel.WEB
    assert trace_document(simulated, Outcome(answered_state(), 900), BUILD)["channel"] == Channel.WHATSAPP_SIM


def test_times_are_always_recorded():
    trace = document(answered_state())
    assert trace["totalMs"] == 930.0
    assert trace["llm"]["ms"] == 800.1
    assert [step["ms"] for step in trace["steps"]] == [4.2, 9.0, 812.5]


def test_no_question_answer_or_fact_value_is_stored():
    trace = document(answered_state())
    stored = str(trace)
    assert "casaco" not in stored and "devolver" not in stored and "whatsapp" not in stored
    assert trace["steps"][0]["detail"]["facts"] == ["contact_channel"]


def test_cost_is_tokens_times_configured_price():
    llm = document(answered_state())["llm"]
    assert (llm["inputTokens"], llm["outputTokens"]) == (1000, 100)
    assert llm["costUsd"] == 0.00021
    assert (llm["model"], llm["mode"]) == ("gpt-4o-mini", "live")


def test_replayed_answer_is_marked():
    state = answered_state()
    state["trace"][-1]["detail"]["model"] = "gpt-4o-mini (replay)"
    llm = document(state)["llm"]
    assert (llm["model"], llm["mode"]) == ("gpt-4o-mini", "replay")


def test_not_found_when_no_source_or_no_order():
    assert document(answered_state(no_context=True))["notFound"] is True
    assert document(answered_state(route=Route.ORDERS, orders=[]))["notFound"] is True
    assert document(answered_state(route=Route.ORDERS, orders=[{"_id": "ORD-1"}]))["notFound"] is False
    assert document(answered_state())["notFound"] is False


def test_turn_without_llm_has_zero_tokens():
    llm = document(answered_state(trace=[]))["llm"]
    assert llm == {
        "model": None,
        "mode": None,
        "calls": 0,
        "inputTokens": 0,
        "outputTokens": 0,
        "ms": 0.0,
        "costUsd": 0.0,
    }


def test_failed_turn_keeps_who_when_and_the_error():
    trace = document(None, error="UnknownCustomer")
    assert trace["error"] == "UnknownCustomer"
    assert (trace["customerId"], trace["locale"], trace["totalMs"]) == ("CUS-0020", "pt-BR", 930.0)
    assert trace["steps"] == [] and trace["route"] is None


class Inserted:
    inserted_id = "665f00000000000000000001"


class Collection:
    def __init__(self, fail: bool = False):
        self.fail = fail
        self.documents = []

    def insert_one(self, document):
        if self.fail:
            raise AutoReconnect("cluster unreachable")
        self.documents.append(document)
        return Inserted()


def test_save_reports_the_write_as_an_atlas_io_step():
    collection = Collection()
    saved = TraceStore(collection).save(document(answered_state()))
    assert saved.trace_id == Inserted.inserted_id
    assert (saved.step["op"], saved.step["collection"]) == ("write", db.AGENT_TRACES)
    assert len(collection.documents) == 1


def test_failed_write_does_not_raise():
    saved = TraceStore(Collection(fail=True)).save(document(answered_state()))
    assert saved.trace_id is None and saved.step["detail"] == {"saved": False}


def test_outcome_is_one_word_for_charts():
    assert document(answered_state())["outcome"] == "answered"
    assert document(answered_state(no_context=True))["outcome"] == "not_found"
    assert document(answered_state(route=Route.REFUSE))["outcome"] == "refused"
    assert document(answered_state(route=Route.FORGET))["outcome"] == "forgotten"
    assert document(None, error="AutoReconnect")["outcome"] == "error"


def test_a_node_with_two_rows_is_timed_once():
    state = answered_state(
        trace=[
            {"node": "load_memory", "op": "read", "collection": db.CHECKPOINTS, "ms": 6.9, "node_ms": 6.9},
            {"node": "load_memory", "op": "read", "collection": db.MEMORIES, "ms": 6.9, "node_ms": 6.9},
            {"node": "forget", "op": "write", "collection": db.MEMORIES, "ms": 75.1, "node_ms": 75.1},
            {"node": "forget", "op": "write", "collection": db.MEMORY_AUDIT, "ms": 75.1, "node_ms": 75.1},
        ]
    )
    nodes = document(state)["nodes"]
    assert nodes == [{"node": "load_memory", "ms": 6.9}, {"node": "forget", "ms": 75.1}]
    assert sum(node["ms"] for node in nodes) <= document(state)["totalMs"]


def test_every_llm_call_counts_in_tokens_time_and_cost():
    state = answered_state()
    extraction = {
        "node": "memory_policy",
        "op": "llm",
        "collection": None,
        "ms": 410.0,
        "detail": {"model": "gpt-4o-mini", "tokens": {"input_tokens": 200, "output_tokens": 20}},
    }
    state["trace"].insert(1, extraction)
    llm = document(state)["llm"]
    assert (llm["calls"], llm["inputTokens"], llm["outputTokens"]) == (2, 1200, 120)
    assert llm["ms"] == 1210.1  # 800.1 of the answer + 410.0 of the extraction
    assert llm["costUsd"] == PRICE.cost_usd(1200, 120)
