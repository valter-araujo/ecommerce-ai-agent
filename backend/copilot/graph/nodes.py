"""The graph nodes. Each one is a plain function: state in, partial state out.

Deterministic: resolve_scope, load_memory, route (rules), retrieve, orders_lookup,
refuse, forget, memory_policy. Delegated to the LLM: answer, the routing tie-break
and the fact proposal inside memory_policy.
"""

import time
from dataclasses import dataclass
from typing import Callable

from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableConfig
from pymongo.database import Database

from copilot import db
from copilot.config import Settings
from copilot.llm import CopilotLLM
from copilot.memory import policy
from copilot.memory.long_term import LongTermMemory, namespace
from copilot.tools import guardrails
from copilot.tools.orders_lookup import MAX_ORDERS, lookup_orders
from copilot.tools.semantic_search import CANDIDATES_PER_RESULT, regions_for, search_knowledge
from copilot.tracing import event, traced


@dataclass
class Deps:
    settings: Settings
    llm: CopilotLLM
    embed_query: Callable[[str], list[float]]
    app_db: Database  # copilot_app: memory and knowledge
    retail_db: Database  # retail_ro: read-only retail data (customers, orders, shipments)
    memory: LongTermMemory


def last_user_text(state) -> str:
    """The latest HUMAN message. After `answer`, the last message is the AI reply,
    and facts must never come from the AI's own words."""
    return next(m.content for m in reversed(state["messages"]) if m.type == "human")


def thread_of(config: RunnableConfig) -> str:
    return config["configurable"]["thread_id"]


def make_nodes(deps: Deps) -> dict:
    s = deps.settings

    @traced("resolve_scope")
    def resolve_scope(state, config: RunnableConfig):
        # The customer comes from the server session (config), never from the message or the LLM.
        customer_id = config["configurable"]["customer_id"]
        customer = deps.retail_db[db.CUSTOMERS].find_one(
            {"_id": customer_id, "tenantId": s.tenant_id}, {"_id": 1, "tenantId": 1, "region": 1, "tier": 1, "displayName": 1})
        if customer is None:
            raise ValueError(f"unknown customer {customer_id}")
        trace = [event("resolve_scope", "read", db.CUSTOMERS, {"filter": {"_id": customer_id}, "region": customer["region"]})]
        # Reset per-turn fields; messages are kept by the checkpointer.
        return {"customer": customer, "context": [], "orders": [], "no_context": False, "reply": "", "trace": trace}

    @traced("load_memory")
    def load_memory(state):
        facts = deps.memory.load(state["customer"])
        turns = len(state["messages"])
        trace = state["trace"] + [
            event("load_memory", "read", db.CHECKPOINTS, {"thread_messages": turns}),
            event("load_memory", "read", db.MEMORIES, {"namespace": "/".join(namespace(state["customer"])), "facts": facts}),
        ]
        return {"facts": facts, "trace": trace}

    @traced("route")
    def route(state):
        text = last_user_text(state)
        if policy.is_forget_request(text):
            chosen, reason = "forget", "forget_request"
        else:
            chosen, reason = guardrails.route_by_rules(text)
        op = "decide"
        if chosen is None:  # no rule matched: the LLM breaks the tie among safe routes only
            chosen, reason, op = deps.llm.classify_route(text), "llm_tie_break", "llm"
        return {"route": chosen, "route_reason": reason,
                "trace": state["trace"] + [event("route", op, None, {"route": chosen, "reason": reason})]}

    @traced("retrieve")
    def retrieve(state):
        customer = state["customer"]
        vector = deps.embed_query(last_user_text(state))
        kept, hits = search_knowledge(deps.app_db[db.KNOWLEDGE], vector, customer["tenantId"], customer["region"],
                                      s.retrieval_limit, s.retrieval_min_score)
        detail = {"filter": {"tenantId": customer["tenantId"], "region": regions_for(customer["region"])},
                  "numCandidates": s.retrieval_limit * CANDIDATES_PER_RESULT, "limit": s.retrieval_limit, "min_score": s.retrieval_min_score,
                  "hits": [{"id": h["_id"], "score": round(h["score"], 3), "kept": h in kept} for h in hits]}
        return {"context": kept, "no_context": not kept,
                "trace": state["trace"] + [event("retrieve", "read", db.KNOWLEDGE, detail)]}

    @traced("orders_lookup")
    def orders_lookup(state):
        orders, query = lookup_orders(deps.retail_db, state["customer"], last_user_text(state))
        detail = {"filter": query, "limit": MAX_ORDERS, "user": "retail_ro (read-only)", "found": [o["_id"] for o in orders]}
        return {"orders": orders, "trace": state["trace"] + [event("orders_lookup", "read", db.ORDERS, detail)]}

    @traced("answer")
    def answer(state):
        if state["route"] == "retrieve" and state["no_context"]:
            reply, op, detail = guardrails.NOT_FOUND, "decide", {"reason": "below_score_floor"}
        else:
            started = time.perf_counter()
            reply = deps.llm.answer(context_block(state), state["messages"][-10:])
            op = "llm"
            detail = {"model": s.llm_model, "tokens": deps.llm.usage, "llm_ms": round((time.perf_counter() - started) * 1000)}
        return {"reply": reply, "messages": [AIMessage(reply)], "trace": state["trace"] + [event("answer", op, None, detail)]}

    @traced("refuse")
    def refuse(state):
        reply = guardrails.REFUSALS[state["route_reason"]]
        return {"reply": reply, "messages": [AIMessage(reply)],
                "trace": state["trace"] + [event("refuse", "decide", None, {"reason": state["route_reason"]})]}

    @traced("forget")
    def forget(state, config: RunnableConfig):
        removed = deps.memory.forget_all(state["customer"], thread_of(config))
        reply = f"Done. I removed {removed} saved preference(s). The removal is recorded in the audit log."
        trace = state["trace"] + [event("forget", "write", db.MEMORIES, {"deleted": removed}),
                                  event("forget", "write", db.MEMORY_AUDIT, {"op": "delete", "count": removed})]
        return {"reply": reply, "messages": [AIMessage(reply)], "facts": {}, "trace": trace}

    @traced("memory_policy")
    def memory_policy(state, config: RunnableConfig):
        text = last_user_text(state)
        trace = list(state["trace"])
        if not policy.should_extract(text):
            trace.append(event("memory_policy", "decide", None, {"extract": False, "reason": "no_preference_cue"}))
            return {"trace": trace}
        facts = dict(state.get("facts", {}))
        for candidate in deps.llm.extract_facts(text):
            decision = policy.decide(candidate.type, candidate.value, candidate.confidence, text)
            if decision.accepted:
                op = deps.memory.remember(state["customer"], decision.type, decision.value, thread_of(config))
                facts[decision.type] = decision.value
            else:
                deps.memory.reject(state["customer"], decision.type, decision.value, decision.reason, thread_of(config))
                op = "reject"
            trace.append(event("memory_policy", "write" if op != "unchanged" else "decide", db.MEMORIES if decision.accepted else db.MEMORY_AUDIT,
                               {"type": decision.type, "value": decision.value, "op": op, "reason": decision.reason}))
        return {"facts": facts, "trace": trace}

    return {"resolve_scope": resolve_scope, "load_memory": load_memory, "route": route, "retrieve": retrieve,
            "orders_lookup": orders_lookup, "answer": answer, "refuse": refuse, "forget": forget,
            "memory_policy": memory_policy}


def context_block(state) -> str:
    """What the LLM sees besides the conversation: facts, numbered sources, orders."""
    lines = [f"Customer region: {state['customer']['region']}, tier: {state['customer']['tier']}"]
    if state.get("facts"):
        lines.append("Saved preferences: " + ", ".join(f"{k}={v}" for k, v in state["facts"].items()))
    for n, chunk in enumerate(state.get("context", []), start=1):
        lines.append(f"[{n}] {chunk['source']} - {chunk['section']}: {chunk['text']}")
    for order in state.get("orders", []):
        lines.append(f"Order {order['_id']}: status={order['status']}, placed={order['placedAt']:%Y-%m-%d}, "
                     f"items={[i['name'] for i in order['items']]}, shipment={order.get('shipment')}")
    if state["route"] == "orders" and not state.get("orders"):
        lines.append("No order found for this customer with that reference.")
    return "\n".join(lines)
