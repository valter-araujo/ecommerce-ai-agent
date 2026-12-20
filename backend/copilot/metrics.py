"""Prometheus metrics of the agent (DIF-02, band 2), read by the collector and sent to Grafana Cloud.

One source of truth: every number comes from the agent_traces document that Agent.ask
already builds, so Grafana and Atlas Charts never disagree. The catalogue is closed
(docs/metrics.md): every label has a short, fixed set of values, and no label carries a
person (no customer, session, IP or text).

The metrics listen on their own port inside the Docker network. Neither nginx nor Caddy
routes it, so it is never public. Observability never stops the product: a port that
cannot be opened is logged and the API goes on.
"""

import logging

from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram, start_http_server

from copilot import db

log = logging.getLogger("copilot.metrics")

PREFIX = "retail_agent"
UNKNOWN = "unknown"
# Seconds. From a routing decision (milliseconds) to a slow LLM answer (several seconds).
NODE_BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0)
TURN_BUCKETS = (0.1, 0.25, 0.5, 1.0, 1.5, 2.0, 3.0, 5.0, 8.0, 15.0)
MILLISECONDS_PER_SECOND = 1000

# The only values each label may take; anything else is counted as "unknown", so a bug or a new
# route can never open new series by itself.
ROUTES = frozenset({"retrieve", "orders", "direct", "refuse", "forget"})
OUTCOMES = frozenset({"answered", "not_found", "refused", "forgotten", "error"})
MODES = frozenset({"agent", "customer"})
LOCALES = frozenset({"en", "pt-BR", "es"})
SOURCES = frozenset({"live", "replay", "synthetic"})
NODES = frozenset(
    {
        "resolve_scope",
        "load_memory",
        "route",
        "memory_policy",
        "retrieve",
        "orders_lookup",
        "answer",
        "refuse",
        "forget",
    }
)
MEMORY_OPS = frozenset({"read", "write"})


def allowed(value: str | None, values: frozenset) -> str:
    return value if value in values else UNKNOWN


class AgentMetrics:
    """The agent's series. Own registry, so tests can build one each and nothing global leaks."""

    def __init__(self, registry: CollectorRegistry | None = None):
        self.registry = registry or CollectorRegistry()
        self.turns = Counter(
            f"{PREFIX}_turns",
            "Questions answered by the agent, by route and outcome (outcome not_found = «não encontrei»).",
            ["route", "outcome", "mode", "locale", "source"],
            registry=self.registry,
        )
        self.turn_seconds = Histogram(
            f"{PREFIX}_turn_duration_seconds",
            "Wall time of one question, graph start to answer.",
            ["source"],
            buckets=TURN_BUCKETS,
            registry=self.registry,
        )
        self.node_seconds = Histogram(
            f"{PREFIX}_node_duration_seconds",
            "Wall time of each graph node in one question.",
            ["node"],
            buckets=NODE_BUCKETS,
            registry=self.registry,
        )
        self.llm_tokens = Counter(
            f"{PREFIX}_llm_tokens",
            "Tokens reported by the LLM, summed over all calls of a question.",
            ["direction", "source"],
            registry=self.registry,
        )
        self.llm_cost = Counter(
            f"{PREFIX}_llm_cost_usd",
            "Estimated LLM cost in US dollars, from the configured price per million tokens.",
            ["source"],
            registry=self.registry,
        )
        self.memory_ops = Counter(
            f"{PREFIX}_memory_ops",
            "Long-term memory reads and writes (agent_memories), as the graph reported them.",
            ["op"],
            registry=self.registry,
        )
        self.build_info = Gauge(
            f"{PREFIX}_build_info",
            "Always 1; the label says which commit answers.",
            ["version"],
            registry=self.registry,
        )

    def set_version(self, version: str) -> None:
        self.build_info.labels(version=version).set(1)

    def record_turn(self, trace: dict) -> None:
        """Count one agent_traces document. Never raises: a metrics bug must not fail an answer."""
        try:
            self._record(trace)
        except Exception as error:  # noqa: BLE001 - observability never stops the product
            log.warning("turn not counted in metrics: %s", type(error).__name__)

    def _record(self, trace: dict) -> None:
        source = allowed(trace.get("source"), SOURCES)
        self.turns.labels(
            route=allowed(trace.get("route"), ROUTES),
            outcome=allowed(trace.get("outcome"), OUTCOMES),
            mode=allowed(trace.get("role"), MODES),
            locale=allowed(trace.get("locale"), LOCALES),
            source=source,
        ).inc()
        self.turn_seconds.labels(source=source).observe(seconds(trace.get("totalMs", 0.0)))
        for node in trace.get("nodes", []):
            self.node_seconds.labels(node=allowed(node["node"], NODES)).observe(seconds(node["ms"]))
        self._record_llm(trace.get("llm", {}), source)
        for step in trace.get("steps", []):
            if step.get("collection") == db.MEMORIES and step.get("op") in MEMORY_OPS:
                self.memory_ops.labels(op=step["op"]).inc()

    def _record_llm(self, llm: dict, source: str) -> None:
        self.llm_tokens.labels(direction="input", source=source).inc(llm.get("inputTokens", 0))
        self.llm_tokens.labels(direction="output", source=source).inc(llm.get("outputTokens", 0))
        self.llm_cost.labels(source=source).inc(llm.get("costUsd", 0.0))


def seconds(milliseconds: float) -> float:
    return milliseconds / MILLISECONDS_PER_SECOND


def serve(registry: CollectorRegistry, port: int) -> bool:
    """Expose /metrics of one registry on its own port. 0 turns it off. Returns whether it is listening."""
    if port == 0:
        return False
    try:
        start_http_server(port, registry=registry)
    except OSError as error:
        log.warning("metrics port %s not opened: %s", port, type(error).__name__)
        return False
    log.info("metrics on :%s/metrics", port)
    return True


class ComponentMetrics:
    """retail_component_up{component}: 1 = up, 0 = down or not configured. The board sets it on each change.

    The API's own state is Prometheus' up{job="retail-api"}: a process that does not answer cannot say so itself.
    """

    def __init__(self, registry: CollectorRegistry):
        self.up = Gauge(
            "retail_component_up",
            "1 when the component answers, 0 when it is down or not configured (copilot/components.py).",
            ["component"],
            registry=registry,
        )

    def record(self, component: str, up: bool) -> None:
        self.up.labels(component=component).set(1 if up else 0)
