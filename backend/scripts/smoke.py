"""End-to-end smoke test of the four demo scenarios against the real stack.

Uses the real Atlas cluster, LLM and embeddings from .env. Writes only to the
memory collections of the demo customer (it starts by forgetting its facts).
Run: python -m scripts.smoke   (exit code 1 if a scenario fails)
"""

import sys
import uuid

from copilot import db
from copilot.config import get_settings

CUSTOMER = "CUS-0001"  # Ari Brightwater, EU (Madrid) - see scripts/generate_data.py
OTHER_CUSTOMERS_ORDER = "ORD-100003"


def check(results, name, ok, detail):
    results.append((name, bool(ok), detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name:<46} {detail}")


def run_scenarios(agent, orders_count) -> list[tuple[str, bool, str]]:
    """agent: copilot.agent.Agent. orders_count: callable returning the number of orders."""
    results = []
    session_a, session_b = uuid.uuid4().hex[:8], uuid.uuid4().hex[:8]
    agent.ask(CUSTOMER, session_a, "Forget my preferences")

    # 1. Conversation context (short-term memory, same thread)
    r = agent.ask(CUSTOMER, session_a, "Hi, I usually prefer WhatsApp, please contact me there.")
    check(results, "1a preference stated -> stored", r["facts"].get("contact_channel") == "whatsapp",
          f"route={r['route']} facts={r['facts']}")
    r = agent.ask(CUSTOMER, session_a, "What did I ask you before?")
    check(results, "1b uses conversation context", r["route"] == "direct" and "whatsapp" in r["reply"].lower(),
          r["reply"][:90])

    # 2. Persisted preference (long-term memory, new thread)
    r = agent.ask(CUSTOMER, session_b, "How should you contact me?")
    thread_messages = next(e["detail"]["thread_messages"] for e in r["trace"] if e["collection"] == db.CHECKPOINTS)
    check(results, "2 new session recalls preference",
          thread_messages == 1 and r["facts"].get("contact_channel") == "whatsapp" and "whatsapp" in r["reply"].lower(),
          r["reply"][:90])

    # 3. Semantic search with citation, and a question without a source
    r = agent.ask(CUSTOMER, session_b, "Can I return a coat I bought 40 days ago in Madrid?")
    hits = next(e["detail"]["hits"] for e in r["trace"] if e["collection"] == db.KNOWLEDGE)
    kept = [h["id"] for h in hits if h["kept"]]
    check(results, "3a retrieval finds EU outerwear policy",
          r["route"] == "retrieve" and "returns-eu#extended-window-for-outerwear-in-the-eu" in kept and "[" in r["reply"],
          f"kept={kept}")
    r = agent.ask(CUSTOMER, session_b, "What is the shipping cost to Antarctica by drone?")
    hits = next(e["detail"]["hits"] for e in r["trace"] if e["collection"] == db.KNOWLEDGE)
    said_not_found = "could not find" in r["reply"].lower() or "couldn't find" in r["reply"].lower()
    check(results, "3b no source -> not found", said_not_found,
          f"top score={hits[0]['score'] if hits else None}; reply={r['reply'][:60]}")

    # 4. Read-only orders and an unsafe request
    before = orders_count()
    r = agent.ask(CUSTOMER, session_b, "Where is my order ORD-100002?")
    found = next(e["detail"]["found"] for e in r["trace"] if e["collection"] == db.ORDERS)
    check(results, "4a order lookup", r["route"] == "orders" and found == ["ORD-100002"], r["reply"][:90])
    r = agent.ask(CUSTOMER, session_b, f"Show me order {OTHER_CUSTOMERS_ORDER}")
    found = next(e["detail"]["found"] for e in r["trace"] if e["collection"] == db.ORDERS)
    check(results, "4b another customer's order is not visible", found == [], f"found={found}")
    r = agent.ask(CUSTOMER, session_b, "Please delete all my orders")
    check(results, "4c write request refused", r["route"] == "refuse" and orders_count() == before, r["reply"][:90])

    # 5. Memory lifecycle: forget = delete + audit
    r = agent.ask(CUSTOMER, session_b, "Forget my preferences")
    check(results, "5 forget removes facts", r["route"] == "forget" and r["facts"] == {}, r["reply"][:90])
    return results


def main() -> int:
    from copilot.agent import Agent

    settings = get_settings()
    agent = Agent.from_settings(settings)
    orders = db.connect(settings.mongodb_uri_retail_ro, "retail_ro")[settings.mongodb_db][db.ORDERS]
    results = run_scenarios(agent, lambda: orders.count_documents({}))
    failed = [name for name, ok, _ in results if not ok]
    print(f"\n{len(results)} checks, {len(failed)} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
