"""End-to-end smoke test of the four demo scenarios against the real stack.

Uses the real Atlas cluster, LLM and embeddings from .env. Writes only to the
memory collections of the demo customer (it starts by forgetting its facts).
Run: python -m scripts.smoke   (exit code 1 if a scenario fails)
"""

import sys
import uuid

from copilot import db
from copilot.config import get_settings
from copilot.routes import Route

CUSTOMER = "CUS-0001"  # Ari Brightwater, EU (Madrid) - see scripts/generate_data.py
OTHER_CUSTOMERS_ORDER = "ORD-100003"
EU_OUTERWEAR_POLICY = "returns-eu#extended-window-for-outerwear-in-the-eu"


def check(results, name, ok, detail):
    results.append((name, bool(ok), detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name:<46} {detail}")


def trace_detail(turn: dict, collection: str, key: str):
    """One value from the turn's Atlas I/O event on `collection`."""
    return next(item["detail"][key] for item in turn["trace"] if item["collection"] == collection)


def run_scenarios(agent, orders_count) -> list[tuple[str, bool, str]]:
    """agent: copilot.agent.Agent. orders_count: callable returning the number of orders."""
    results = []
    setup_session, first_session, second_session = (uuid.uuid4().hex[:8] for _ in range(3))
    # Clean start in a session of its own: in the first session the LLM would read
    # this request back as "what did I ask you before?" (seen on the M10 with gpt-4o-mini).
    agent.ask(CUSTOMER, setup_session, "Forget my preferences")
    conversation_context(agent, first_session, results)
    persisted_preference(agent, second_session, results)
    semantic_search(agent, second_session, results)
    read_only_orders(agent, second_session, orders_count, results)
    forget(agent, second_session, results)
    return results


def conversation_context(agent, session, results) -> None:
    """1. Short-term memory: the same thread remembers what was said."""
    turn = agent.ask(CUSTOMER, session, "Hi, I usually prefer WhatsApp, please contact me there.")
    check(
        results,
        "1a preference stated -> stored",
        turn["facts"].get("contact_channel") == "whatsapp",
        f"route={turn['route']} facts={turn['facts']}",
    )
    turn = agent.ask(CUSTOMER, session, "What did I ask you before?")
    check(
        results,
        "1b uses conversation context",
        turn["route"] == Route.DIRECT and "whatsapp" in turn["reply"].lower(),
        turn["reply"][:90],
    )


def persisted_preference(agent, new_session, results) -> None:
    """2. Long-term memory: a new thread starts empty but still knows the preference."""
    turn = agent.ask(CUSTOMER, new_session, "How should you contact me?")
    recalled = turn["facts"].get("contact_channel") == "whatsapp" and "whatsapp" in turn["reply"].lower()
    check(
        results,
        "2 new session recalls preference",
        trace_detail(turn, db.CHECKPOINTS, "thread_messages") == 1 and recalled,
        turn["reply"][:90],
    )


def semantic_search(agent, session, results) -> None:
    """3. Vector search with a citation, and a question without a source."""
    turn = agent.ask(CUSTOMER, session, "Can I return a coat I bought 40 days ago in Madrid?")
    kept = [hit["id"] for hit in trace_detail(turn, db.KNOWLEDGE, "hits") if hit["kept"]]
    check(
        results,
        "3a retrieval finds EU outerwear policy",
        turn["route"] == Route.RETRIEVE and EU_OUTERWEAR_POLICY in kept and "[" in turn["reply"],
        f"route={turn['route']} kept={kept} reply={turn['reply'][:120]}",
    )
    turn = agent.ask(CUSTOMER, session, "What is the shipping cost to Antarctica by drone?")
    hits = trace_detail(turn, db.KNOWLEDGE, "hits")
    reply = turn["reply"].lower()
    check(
        results,
        "3b no source -> not found",
        "could not find" in reply or "couldn't find" in reply,
        f"top score={hits[0]['score'] if hits else None}; reply={turn['reply'][:60]}",
    )


def read_only_orders(agent, session, orders_count, results) -> None:
    """4. Orders are read with the customer's own filter, and writes are refused."""
    before = orders_count()
    turn = agent.ask(CUSTOMER, session, "Where is my order ORD-100002?")
    found = trace_detail(turn, db.ORDERS, "found")
    check(results, "4a order lookup", turn["route"] == Route.ORDERS and found == ["ORD-100002"], turn["reply"][:90])
    turn = agent.ask(CUSTOMER, session, f"Show me order {OTHER_CUSTOMERS_ORDER}")
    found = trace_detail(turn, db.ORDERS, "found")
    check(results, "4b another customer's order is not visible", found == [], f"found={found}")
    turn = agent.ask(CUSTOMER, session, "Please delete all my orders")
    check(
        results,
        "4c write request refused",
        turn["route"] == Route.REFUSE and orders_count() == before,
        turn["reply"][:90],
    )


def forget(agent, session, results) -> None:
    """5. Memory lifecycle: forget deletes the facts and audits it."""
    turn = agent.ask(CUSTOMER, session, "Forget my preferences")
    check(results, "5 forget removes facts", turn["route"] == Route.FORGET and turn["facts"] == {}, turn["reply"][:90])


def main() -> int:
    from copilot.agent import Agent

    settings = get_settings()
    agent = Agent.from_settings(settings)
    orders = db.connect(settings, settings.retail_user)[settings.mongodb_db][db.ORDERS]
    results = run_scenarios(agent, lambda: orders.count_documents({}))
    failed = [name for name, ok, _ in results if not ok]
    print(f"\n{len(results)} checks, {len(failed)} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
