"""Fabricated agent traces, so Atlas Charts has volume before real traffic exists.

Every document is built by the same code as a real trace (copilot.trace_store) and is
marked source="synthetic"; charts must filter on source. Times and tokens are plausible
ranges, not measurements. Deterministic: the same seed gives the same documents.

  make traces-synthetic          insert ~1,500 traces over the last 14 days (seed_admin)
  make traces-synthetic-clear    delete only the synthetic traces
"""

import argparse
import random
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from copilot import db
from copilot.config import get_settings
from copilot.memory.policy import ALLOWED
from copilot.roles import Role
from copilot.routes import Route
from copilot.trace_store import Build, LlmPrice, Outcome, Source, Turn, trace_document
from copilot.tracing import event
from scripts.seed import load_seed_documents

RANDOM_SEED = 9
QUESTIONS = 1500
DAYS = 14
QUESTIONS_PER_SESSION = (1, 6)
LOCALES = {"en": 4, "pt-BR": 4, "es": 2}
ROUTES = {Route.RETRIEVE: 50, Route.ORDERS: 30, Route.DIRECT: 12, Route.REFUSE: 6, Route.FORGET: 2}
ROLES = {Role.CUSTOMER: 7, Role.AGENT: 3}
NOT_FOUND_CHANCE = 0.06
ORDER_MISSING_CHANCE = 0.08
LLM_TIE_BREAK_CHANCE = 0.10
FACT_WRITE_CHANCE = 0.10
BUSY_HOURS_UTC = range(12, 23)  # 9:00 to 19:59 in Brasília
BUSY_HOUR_WEIGHT = 4
MODEL = "gpt-4o-mini"


@dataclass(frozen=True)
class Customer:
    id: str
    region: str


class TurnFactory:
    """Builds one plausible turn state: the steps a real graph run would leave for a route."""

    def __init__(self, rng: random.Random):
        self.rng = rng

    def ms(self, low: float, high: float) -> float:
        return round(self.rng.uniform(low, high), 1)

    def state(self, customer: Customer, route: str) -> dict:
        # Graph order since PR 66: route -> memory_policy -> branch -> answer.
        steps = self.common_steps(customer, route) + self.memory_steps(route) + self.route_steps(route)
        found = self.rng.random() >= NOT_FOUND_CHANCE
        orders = [{"_id": "ORD"}] if route == Route.ORDERS and self.rng.random() >= ORDER_MISSING_CHANCE else []
        if route == Route.RETRIEVE and not found:
            steps = [step for step in steps if step["node"] != "answer"]
            steps.append(self.timed(event("answer", "decide", None, {"reason": "below_score_floor"}), 0.2, 1))
        return {
            "customer": {"_id": customer.id, "region": customer.region},
            "route": route,
            "route_reason": "synthetic",
            "no_context": route == Route.RETRIEVE and not found,
            "orders": orders,
            "trace": with_node_times(steps),
        }

    def timed(self, step: dict, low: float, high: float) -> dict:
        return {**step, "ms": self.ms(low, high)}

    def common_steps(self, customer: Customer, route: str) -> list[dict]:
        tie_break = self.rng.random() < LLM_TIE_BREAK_CHANCE and route in Route.LLM_CHOICES
        route_step = event("route", "llm" if tie_break else "decide", None, {"route": route})
        return [
            self.timed(event("resolve_scope", "read", db.CUSTOMERS, {"region": customer.region}), 4, 20),
            self.timed(event("load_memory", "read", db.CHECKPOINTS, {}), 3, 12),
            self.timed(event("load_memory", "read", db.MEMORIES, {"facts": {}}), 3, 12),
            self.timed(route_step, 300, 900) if tie_break else self.timed(route_step, 0.1, 2),
        ]

    def route_steps(self, route: str) -> list[dict]:
        if route == Route.RETRIEVE:
            return [self.timed(event("retrieve", "read", db.KNOWLEDGE, {}), 40, 160), self.answer()]
        if route == Route.ORDERS:
            return [
                self.timed(event("orders_lookup", "read", db.ORDERS, {}), 5, 25),
                self.timed(event("orders_lookup", "read", db.SHIPMENTS, {}), 3, 15),
                self.answer(),
            ]
        if route == Route.DIRECT:
            return [self.answer()]
        if route == Route.REFUSE:
            return [self.timed(event("refuse", "decide", None, {}), 0.1, 1)]
        return [
            self.timed(event("forget", "write", db.MEMORIES, {}), 5, 20),
            self.timed(event("forget", "write", db.MEMORY_AUDIT, {}), 3, 10),
        ]

    def answer(self) -> dict:
        llm_ms = self.ms(500, 2200)
        tokens = {"input_tokens": self.rng.randint(600, 1400), "output_tokens": self.rng.randint(40, 160)}
        detail = {"model": MODEL, "tokens": tokens, "llm_ms": llm_ms}
        return {**event("answer", "llm", None, detail), "ms": round(llm_ms + self.ms(1, 5), 1)}

    def memory_steps(self, route: str) -> list[dict]:
        if route in (Route.REFUSE, Route.FORGET):
            skipped = event("memory_policy", "decide", None, {"extract": False, "reason": f"{route}_route"})
            return [self.timed(skipped, 0.1, 1)]
        if self.rng.random() < FACT_WRITE_CHANCE:
            fact = {"type": self.rng.choice(sorted(ALLOWED)), "op": "create"}
            return [self.timed(event("memory_policy", "write", db.MEMORIES, fact), 300, 800)]
        return [self.timed(event("memory_policy", "decide", None, {"extract": False}), 0.1, 1)]


def with_node_times(steps: list[dict]) -> list[dict]:
    """Like copilot.tracing.traced: every row of a node carries the node's wall time (here, the sum of its rows)."""
    totals: dict[str, float] = {}
    for step in steps:
        totals[step["node"]] = round(totals.get(step["node"], 0.0) + step["ms"], 1)
    return [{**step, "node_ms": totals[step["node"]]} for step in steps]


def weighted(rng: random.Random, weights: dict[str, int]) -> str:
    return rng.choices(list(weights), weights=list(weights.values()))[0]


def load_customers() -> list[Customer]:
    return [Customer(item["_id"], item["region"]) for item in load_seed_documents(db.CUSTOMERS)]


def random_moment(rng: random.Random, now: datetime) -> datetime:
    """A moment in the last DAYS days, more often in Brasília business hours."""
    hours = [hour for hour in range(24) for _ in range(BUSY_HOUR_WEIGHT if hour in BUSY_HOURS_UTC else 1)]
    day = now - timedelta(days=rng.randrange(DAYS))
    moment = day.replace(hour=rng.choice(hours), minute=rng.randrange(60), second=rng.randrange(60), microsecond=0)
    return moment if moment <= now else moment - timedelta(days=1)  # today's later hours have not happened yet


def synthetic_traces(tenant: str, build: Build, count: int = QUESTIONS, seed: int = RANDOM_SEED) -> list[dict]:
    rng = random.Random(seed)
    factory = TurnFactory(rng)
    customers = load_customers()
    now = datetime.now(timezone.utc)
    documents = []
    while len(documents) < count:
        customer, session_id = rng.choice(customers), f"synthetic-{len(documents)}"
        turn = Turn(tenant, customer.id, session_id, weighted(rng, ROLES), weighted(rng, LOCALES))
        start = random_moment(rng, now)
        for index in range(rng.randint(*QUESTIONS_PER_SESSION)):
            state = factory.state(customer, weighted(rng, ROUTES))
            total_ms = round(sum(step["ms"] for step in state["trace"]) + factory.ms(1, 6), 1)
            document = trace_document(turn, Outcome(state, total_ms), build)
            document["at"] = start + timedelta(seconds=40 * index)
            documents.append(document)
    return documents[:count]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--clear", action="store_true", help="delete the synthetic traces and stop")
    args = parser.parse_args()
    settings = get_settings()
    with db.connect(settings, settings.admin_user) as client:
        traces = client[settings.mongodb_db][db.AGENT_TRACES]
        removed = traces.delete_many({"source": Source.SYNTHETIC}).deleted_count
        print(f"deleted {removed} synthetic traces")
        if args.clear:
            return
        price = LlmPrice(settings.llm_price_input_usd_per_million, settings.llm_price_output_usd_per_million)
        build = Build(commit="synthetic", source=Source.SYNTHETIC, price=price)
        inserted = traces.insert_many(synthetic_traces(settings.tenant_id, build)).inserted_ids
        print(f"inserted {len(inserted)} synthetic traces over the last {DAYS} days (source=synthetic)")


if __name__ == "__main__":
    main()
