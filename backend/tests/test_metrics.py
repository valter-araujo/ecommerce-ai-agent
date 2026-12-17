"""Agent metrics (DIF-02): the same numbers as the trace, closed label values, never a person."""

from prometheus_client import generate_latest

from copilot import db
from copilot.metrics import UNKNOWN, AgentMetrics, serve
from copilot.routes import Route
from copilot.trace_store import Build, LlmPrice, Outcome, Source, Turn, trace_document

TURN = Turn(
    tenant="myonlineretail", customer_id="CUS-0020", session_id="secret-session", role="customer", locale="pt-BR"
)
BUILD = Build(commit="abc1234", source=Source.LIVE, price=LlmPrice(0.15, 0.60))


def state(**changes) -> dict:
    base = {
        "customer": {"_id": "CUS-0020", "region": "LATAM"},
        "route": Route.RETRIEVE,
        "no_context": False,
        "trace": [
            {"node": "load_memory", "op": "read", "collection": db.MEMORIES, "ms": 4.0, "node_ms": 6.0, "detail": {}},
            {"node": "retrieve", "op": "read", "collection": db.KNOWLEDGE, "ms": 80.0, "node_ms": 80.0, "detail": {}},
            {
                "node": "answer",
                "op": "llm",
                "collection": None,
                "ms": 1200.0,
                "node_ms": 1210.0,
                "detail": {"model": "gpt-4o-mini", "tokens": {"input_tokens": 1000, "output_tokens": 200}},
            },
        ],
    }
    return base | changes


def sample(metrics: AgentMetrics, name: str, **labels) -> float:
    return metrics.registry.get_sample_value(name, labels) or 0.0


def test_one_turn_counts_route_outcome_nodes_tokens_and_memory():
    metrics = AgentMetrics()
    metrics.record_turn(trace_document(TURN, Outcome(state(), 1500.0), BUILD))
    turn_labels = {"route": "retrieve", "outcome": "answered", "mode": "customer", "locale": "pt-BR", "source": "live"}
    assert sample(metrics, "retail_agent_turns_total", **turn_labels) == 1
    assert sample(metrics, "retail_agent_turn_duration_seconds_sum", source="live") == 1.5
    assert sample(metrics, "retail_agent_node_duration_seconds_sum", node="answer") == 1.21
    assert sample(metrics, "retail_agent_node_duration_seconds_count", node="retrieve") == 1
    assert sample(metrics, "retail_agent_llm_tokens_total", direction="input", source="live") == 1000
    assert sample(metrics, "retail_agent_llm_tokens_total", direction="output", source="live") == 200
    assert round(sample(metrics, "retail_agent_llm_cost_usd_total", source="live"), 8) == 0.00027
    assert sample(metrics, "retail_agent_memory_ops_total", op="read") == 1


def test_not_found_is_its_own_outcome():
    metrics = AgentMetrics()
    metrics.record_turn(trace_document(TURN, Outcome(state(no_context=True), 900.0), BUILD))
    labels = {"route": "retrieve", "outcome": "not_found", "mode": "customer", "locale": "pt-BR", "source": "live"}
    assert sample(metrics, "retail_agent_turns_total", **labels) == 1


def test_unexpected_label_values_fall_into_unknown():
    metrics = AgentMetrics()
    metrics.record_turn({"route": "new-route", "outcome": "answered", "role": "admin", "locale": "fr", "source": "x"})
    labels = {"route": UNKNOWN, "outcome": "answered", "mode": UNKNOWN, "locale": UNKNOWN, "source": UNKNOWN}
    assert sample(metrics, "retail_agent_turns_total", **labels) == 1


def test_no_person_ever_reaches_the_exposition():
    metrics = AgentMetrics()
    metrics.record_turn(trace_document(TURN, Outcome(state(), 1500.0), BUILD))
    exposition = generate_latest(metrics.registry).decode()
    assert "CUS-0020" not in exposition
    assert "secret-session" not in exposition
    assert "LATAM" not in exposition


def test_a_broken_trace_never_raises():
    metrics = AgentMetrics()
    metrics.record_turn({"nodes": [{"no-node-key": 1}]})


def test_build_info_names_the_commit():
    metrics = AgentMetrics()
    metrics.set_version("b22ad18")
    assert sample(metrics, "retail_agent_build_info", version="b22ad18") == 1


def test_port_zero_turns_the_endpoint_off():
    assert serve(AgentMetrics().registry, 0) is False
