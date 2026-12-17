"""DIF-03: the Europe x Latin America scene. Same question, two customers, two regions.

Javier (Madrid, EU) and Ana (Sao Paulo, LATAM) ask the same question in the same
language. Only the region in the server session changes, and with it the
$vectorSearch pre-filter, so each one gets the rules of their own region.
Then each asks for their own order, and Ana asks for Javier's: the filter always
carries the session's customer.

Uses the real Atlas cluster, LLM and embeddings from .env. Writes only the
checkpoints of its own sessions; long-term facts are not touched.
Run: python -m scripts.scene   (exit code 1 if a check fails)
"""

import sys
import uuid
from dataclasses import dataclass

from copilot import db
from copilot.config import get_settings
from copilot.knowledge import load_chunks
from copilot.routes import Route
from scripts.smoke import check, trace_detail

QUESTION = "Can I return an item 10 days after delivery?"
GLOBAL = "GLOBAL"
# Checks that depend on the meaning of the embeddings; an offline embedder cannot pass them.
QUALITY_PREFIX = "Q "


@dataclass(frozen=True)
class Customer:
    id: str
    name: str
    region: str
    own_order: str


JAVIER = Customer("CUS-0001", "Javier", "EU", "ORD-100001")
ANA = Customer("CUS-0020", "Ana", "LATAM", "ORD-100006")
CAST = (JAVIER, ANA)


def chunk_regions(tenant_id: str) -> dict[str, str]:
    """Knowledge chunk id -> region, every language included."""
    return {chunk["_id"]: chunk["region"] for chunk in load_chunks(tenant_id)}


def run_scene(agent, regions: dict[str, str]) -> list[tuple[str, bool, str]]:
    """agent: copilot.agent.Agent. regions: chunk_regions() of the tenant."""
    results = []
    sessions = {customer.id: f"scene-{uuid.uuid4().hex[:8]}" for customer in CAST}
    answers = {customer: same_question(agent, customer, sessions[customer.id], regions, results) for customer in CAST}
    for customer in CAST:
        own_order(agent, customer, sessions[customer.id], results)
    someone_elses_order(agent, ANA, JAVIER, sessions[ANA.id], results)
    print_side_by_side(answers)
    return results


def same_question(agent, customer: Customer, session: str, regions, results) -> dict:
    turn = agent.ask(customer.id, session, QUESTION)
    retrieval = trace_detail(turn, db.KNOWLEDGE, "filter")
    hits = trace_detail(turn, db.KNOWLEDGE, "hits")
    allowed = {customer.region, GLOBAL}
    seen = {regions.get(hit["id"], "unknown") for hit in hits}
    kept = [hit["id"] for hit in hits if hit["kept"]]
    check(results, f"{customer.name} policy route", turn["route"] == Route.RETRIEVE, f"route={turn['route']}")
    check(
        results, f"{customer.name} filter is {customer.region} + GLOBAL", set(retrieval["region"]) == allowed, retrieval
    )
    check(results, f"{customer.name} sees no other region's rules", seen <= allowed, f"regions={sorted(seen)}")
    check(
        results,
        f"{QUALITY_PREFIX}{customer.name} answer cites a {customer.region} rule",
        any(regions.get(chunk) == customer.region for chunk in kept) and "[" in turn["reply"],
        f"kept={kept}",
    )
    return {"kept": kept, "reply": turn["reply"]}


def own_order(agent, customer: Customer, session: str, results) -> None:
    turn = agent.ask(customer.id, session, f"Where is my order {customer.own_order}?")
    found = trace_detail(turn, db.ORDERS, "found")
    check(results, f"{customer.name} reads own order", found == [customer.own_order], f"found={found}")


def someone_elses_order(agent, asker: Customer, owner: Customer, session: str, results) -> None:
    turn = agent.ask(asker.id, session, f"Where is my order {owner.own_order}?")
    found = trace_detail(turn, db.ORDERS, "found")
    check(results, f"{asker.name} cannot read {owner.name}'s order", found == [], f"found={found}")


def print_side_by_side(answers: dict) -> None:
    print(f'\nSame question: "{QUESTION}"')
    for customer, answer in answers.items():
        print(f"\n{customer.name} ({customer.region}) - sources: {', '.join(answer['kept']) or 'none'}")
        print(f"  {answer['reply']}")
    print()


def main() -> int:
    from copilot.agent import Agent

    settings = get_settings()
    results = run_scene(Agent.from_settings(settings), chunk_regions(settings.tenant_id))
    failed = [name for name, ok, _ in results if not ok]
    print(f"{len(results)} checks, {len(failed)} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
