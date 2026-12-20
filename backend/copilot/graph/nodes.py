"""The graph nodes: one method per node, in the order the graph runs them.

Each node takes the state and returns only the fields it changes, plus the
"Atlas I/O" events of what it read, wrote or decided.
Deterministic: resolve_scope, load_memory, route (rules), retrieve, orders_lookup,
refuse, forget, memory_policy. Delegated to the LLM: answer, the routing tie-break
and the fact proposal inside memory_policy.
"""

import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable

from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableConfig
from pymongo.database import Database

from copilot import db
from copilot.config import Settings
from copilot.llm import AnswerStyle, LanguageModel
from copilot.memory import policy
from copilot.memory.long_term import LongTermMemory, MemoryOwner, Origin, Recall, RelevantFact
from copilot.memory.semantic import EMBEDDING_PROVIDER, MEMORY_VECTOR_INDEX
from copilot.memory.topics import RECENT_TOPICS, channel_words, context_line, topic_of
from copilot.regions import shopping_region
from copilot.replies import channel_phrase, earlier_visits_sentence, fixed_reply, saved_facts_sentence
from copilot.roles import CHANNEL_KEY, Channel, Role, known_channel
from copilot.routes import Route
from copilot.tools import guardrails
from copilot.tools.orders_lookup import attach_shipments, find_orders, orders_limit
from copilot.tools.semantic_search import (
    CANDIDATES_PER_RESULT,
    KnowledgeQuery,
    Rerank,
    SearchResult,
    knowledge_locale,
    search_knowledge,
    search_knowledge_reranked,
)
from copilot.tracing import elapsed_ms, event, traced

HISTORY_WINDOW = 10  # latest messages the LLM sees: enough context, bounded cost
CUSTOMER_FIELDS = {"_id": 1, "tenantId": 1, "region": 1, "country": 1, "tier": 1, "displayName": 1}


class UnknownCustomer(LookupError):
    """The session points to a customer that is not in this tenant's data."""


@dataclass
class Deps:
    settings: Settings
    llm: LanguageModel
    embed_query: Callable[[str], list[float]]
    app_db: Database  # copilot_app: memory and knowledge
    retail_db: Database  # retail_ro: read-only retail data (customers, orders, shipments)
    memory: LongTermMemory


class CopilotNodes:
    NAMES = (
        "resolve_scope",
        "load_memory",
        "route",
        "retrieve",
        "orders_lookup",
        "answer",
        "refuse",
        "forget",
        "memory_policy",
    )

    def __init__(self, deps: Deps):
        self.deps = deps
        self.settings = deps.settings

    def by_name(self) -> dict[str, Callable]:
        return {name: getattr(self, name) for name in self.NAMES}

    @traced
    def resolve_scope(self, state, config: RunnableConfig):
        """Customer and role come from the server session (config), never from the message or the LLM."""
        customer_id = config["configurable"]["customer_id"]
        role = config["configurable"].get("role", Role.CUSTOMER)
        if role not in Role.ALL:
            raise ValueError(f"unknown role {role!r}")
        query = {"_id": customer_id, "tenantId": self.settings.tenant_id}
        customer = self.deps.retail_db[db.CUSTOMERS].find_one(query, CUSTOMER_FIELDS)
        if customer is None:
            raise UnknownCustomer(customer_id)
        customer["region"] = shopping_region(customer)  # Mexico is served by the US: policies and stock from there
        channel = origin_of(config).channel
        read = event(
            "resolve_scope",
            "read",
            db.CUSTOMERS,
            {"filter": {"_id": customer_id}, "region": customer["region"], "role": role, "channel": channel},
        )
        # Reset the per-turn fields; messages are kept by the checkpointer.
        return {
            "customer": customer,
            "role": role,
            "channel": channel,
            "context": [],
            "orders": [],
            "no_context": False,
            "reply": "",
            "trace": [read],
        }

    @traced
    def load_memory(self, state, config: RunnableConfig):
        """Short-term memory arrives with the thread; long-term facts are read from the store,
        the ones closest in meaning to the question first (semantic retrieval)."""
        owner = memory_owner(state, config)
        started = time.perf_counter()
        facts = self.deps.memory.load(owner)
        topics = self.deps.memory.recent_topics(owner)
        listed_ms = elapsed_ms(started)
        # The checkpointer read the thread before the graph started: no time is spent on it here.
        thread = event("load_memory", "read", db.CHECKPOINTS, {"thread_messages": len(state["messages"])})
        thread["ms"] = 0.0
        namespace = "/".join(owner.namespace())
        detail = {"namespace": namespace, "facts": facts, "topics": len(topics), "topic_channels": channels_of(topics)}
        store = event("load_memory", "read", db.MEMORIES, detail)
        store["ms"] = listed_ms
        reads = [thread, store]
        if facts or self.deps.memory.semantic_on:  # with Voyage on, the search runs even on an empty memory (0 hits)
            recall = self.deps.memory.recall(owner, last_user_text(state), self.settings.memory_recall_limit)
            facts = most_relevant_first(facts, recall.facts)
            reads.append(recall_event(namespace, recall))
        return {"facts": facts, "topics": topics, "trace": state["trace"] + reads}

    @traced
    def route(self, state):
        """Rules decide first; the LLM only breaks a tie, and only among safe routes."""
        text = last_user_text(state)
        chosen, reason = route_by_rules(text)
        operation = "decide"
        if chosen is None:
            chosen, reason, operation = self.deps.llm.classify_route(text), "llm_tie_break", "llm"
        decided = event("route", operation, None, {"route": chosen, "reason": reason})
        return {"route": chosen, "route_reason": reason, "trace": state["trace"] + [decided]}

    @traced
    def retrieve(self, state):
        """Vector search filtered by tenant, region and language, reranked by Voyage AI in Atlas when on;
        hits below the score floor are dropped."""
        customer = state["customer"]
        query = KnowledgeQuery(
            tenant_id=customer["tenantId"],
            region=customer["region"],
            limit=self.settings.retrieval_limit,
            min_score=self.settings.retrieval_min_score,
            locale=knowledge_locale(state.get("locale")),
        )
        question = last_user_text(state)
        vector = self.deps.embed_query(question)
        rerank = self.rerank()
        collection = self.deps.app_db[db.KNOWLEDGE]
        started = time.perf_counter()
        if rerank is None:
            result = search_knowledge(collection, vector, query)
        else:
            result = search_knowledge_reranked(collection, vector, question, query, rerank)
        detail = retrieve_detail(query, rerank, result)
        if result.reranked:
            detail["rerank"]["ms"] = elapsed_ms(started)  # the Atlas pipeline: $vectorSearch plus $rerank
        read = event("retrieve", "read", db.KNOWLEDGE, detail)
        return {"context": result.kept, "no_context": not result.kept, "trace": state["trace"] + [read]}

    def rerank(self) -> Rerank | None:
        model = self.settings.retrieval_rerank_model
        if not model:
            return None
        return Rerank(model, self.settings.retrieval_rerank_candidates, self.settings.retrieval_rerank_min_score)

    @traced
    def orders_lookup(self, state):
        """Read-only: the filter always carries the session's customer."""
        # Two reads, two rows in Atlas I/O, each with its own time: the answer cites both.
        started = time.perf_counter()
        orders, query = find_orders(self.deps.retail_db, state["customer"], last_user_text(state))
        read_orders = event(
            "orders_lookup",
            "read",
            db.ORDERS,
            {
                "filter": query,
                "limit": orders_limit(query, last_user_text(state)),
                "user": "retail_ro (read-only)",
                "found": [order["_id"] for order in orders],
            },
        )
        read_orders["ms"] = elapsed_ms(started)
        started = time.perf_counter()
        with_shipment = attach_shipments(self.deps.retail_db, orders)
        read_shipments = event(
            "orders_lookup",
            "read",
            db.SHIPMENTS,
            {
                "filter": "orderId in found",
                "user": "retail_ro (read-only)",
                "found": with_shipment,
            },
        )
        read_shipments["ms"] = elapsed_ms(started)
        return {"orders": orders, "trace": state["trace"] + [read_orders, read_shipments]}

    @traced
    def answer(self, state):
        """Some turns have a fixed reply and skip the LLM; the others are written by the LLM."""
        fixed = fixed_answer(state)
        if fixed is not None:
            return fixed
        started = time.perf_counter()
        style = AnswerStyle(role=state["role"], locale=state.get("locale"))
        result = self.deps.llm.answer(context_block(state), history_for_answer(state)[-HISTORY_WINDOW:], style)
        model = f"{self.settings.llm_model} (replay)" if result.replayed else self.settings.llm_model
        detail = {
            "model": model,
            "served_model": result.served_model,
            "tokens": result.tokens,
            "llm_ms": elapsed_ms(started),
        }
        return reply_update(state, result.text, event("answer", "llm", None, detail))

    @traced
    def refuse(self, state):
        reason = state["route_reason"]
        refusal = fixed_reply(state.get("locale"), reason)
        return reply_update(state, refusal, event("refuse", "decide", None, {"reason": reason}))

    @traced
    def forget(self, state, config: RunnableConfig):
        """Deletes every long-term fact of this visitor (or the projector); each deletion is audited."""
        forgotten = self.deps.memory.forget_all(memory_owner(state, config), origin_of(config))
        deleted = event("forget", "write", db.MEMORIES, {"deleted": forgotten.count})
        deleted["ms"] = forgotten.store_ms
        audited = event("forget", "write", db.MEMORY_AUDIT, {"op": "delete", "count": forgotten.count})
        audited["ms"] = forgotten.audit_ms
        update = reply_update(
            state, fixed_reply(state.get("locale"), "forgotten", removed=forgotten.count), deleted, audited
        )
        return {**update, "facts": {}}

    @traced
    def memory_policy(self, state, config: RunnableConfig):
        """What this turn leaves in long-term memory: the preferences the customer stated, then the topic."""
        update = self.preference_facts(state, config)
        noted = self.note_topic(state, config)
        return {**update, "trace": update["trace"] + noted}

    def preference_facts(self, state, config: RunnableConfig) -> dict:
        """The LLM proposes facts from the user's words; policy.decide accepts or rejects each one."""
        text = last_user_text(state)
        reason = skip_reason(state["route"], text)
        if reason:
            skipped = event("memory_policy", "decide", None, {"extract": False, "reason": reason})
            return {"saved_now": {}, "trace": state["trace"] + [skipped]}
        facts = dict(state.get("facts", {}))
        started = time.perf_counter()
        proposal = self.deps.llm.extract_facts(text)
        llm_ms = elapsed_ms(started)
        detail = {
            "model": self.model_label(),
            "served_model": proposal.served_model,
            "candidates": len(proposal.facts),
            "tokens": proposal.tokens,
            "llm_ms": llm_ms,
        }
        saved_now, events = {}, [{**event("memory_policy", "llm", None, detail), "ms": llm_ms}]
        for candidate in proposal.facts:
            started = time.perf_counter()
            decision = policy.decide(candidate.type, candidate.value, candidate.confidence, text)
            operation = self.apply_decision(decision, memory_owner(state, config), origin_of(config))
            if decision.accepted:
                facts[decision.type] = decision.value
                saved_now[decision.type] = decision.value
            events.append({**memory_event(decision, operation, origin_of(config).channel), "ms": elapsed_ms(started)})
        return {"facts": facts, "saved_now": saved_now, "trace": state["trace"] + events}

    def note_topic(self, state, config: RunnableConfig) -> list[dict]:
        """Counts the topic of this question in the customer's recent topics; none for turns without one."""
        topic = topic_of(state["route"], state["route_reason"], last_user_text(state))
        if topic is None:
            return []
        started = time.perf_counter()
        operation = self.deps.memory.note_topic(memory_owner(state, config), topic, today(), origin_of(config))
        detail = {
            "type": RECENT_TOPICS,
            "topic": topic.name,
            "ref": topic.ref,
            "op": f"topic_{operation}",
            "channel": origin_of(config).channel,
        }
        return [{**event("memory_policy", "write", db.MEMORIES, detail), "ms": elapsed_ms(started)}]

    def model_label(self) -> str:
        """The model as the trace shows it; replay mode never calls the provider."""
        replayed = self.settings.llm_mode == "replay"
        return f"{self.settings.llm_model} (replay)" if replayed else self.settings.llm_model

    def apply_decision(self, decision: policy.Decision, owner: MemoryOwner, origin: Origin) -> str:
        """Returns the operation: create | supersede | unchanged | reject."""
        if decision.accepted:
            return self.deps.memory.remember(owner, decision.type, decision.value, origin)
        self.deps.memory.reject(owner, decision.type, decision.value, decision.reason, origin)
        return "reject"


RERANK_PROVIDER = "Voyage AI"  # through Atlas Native Reranking; inference runs on GCP in a US region


def retrieve_detail(query: KnowledgeQuery, rerank: Rerank | None, result: SearchResult) -> dict:
    """What the trace shows of the retrieval: the vector search as it ran, then $rerank when it ran."""
    vector_limit = rerank.candidates if result.reranked else query.limit
    detail = {
        "filter": {"tenantId": query.tenant_id, "region": query.regions, "locale": query.locale},
        "numCandidates": vector_limit * CANDIDATES_PER_RESULT,
        "limit": vector_limit,
        "min_score": rerank.min_score if result.reranked else query.min_score,
        "hits": [hit_detail(hit, hit in result.kept) for hit in result.hits],
    }
    if rerank is not None:
        detail["rerank"] = {
            "provider": RERANK_PROVIDER,
            "model": rerank.model,
            "candidates": rerank.candidates,
            "kept_top": query.limit,
            "status": "on" if result.reranked else "fallback",
        }
        if result.rerank_error:
            detail["rerank"]["error"] = result.rerank_error
    return detail


def hit_detail(hit: dict, kept: bool) -> dict:
    """score decides kept: the rerank score when reranked (the vector score stays beside it)."""
    detail = {"id": hit["_id"], "score": round(hit["score"], 3), "kept": kept}
    if "vectorScore" in hit:
        detail["vector_score"] = round(hit["vectorScore"], 3)
    return detail


def fixed_answer(state) -> dict | None:
    """The reply that needs no LLM, or None: no source above the floor, or nothing earlier to recall."""
    locale = state.get("locale")
    if state["route"] == Route.RETRIEVE and state["no_context"]:
        decided = event("answer", "decide", None, {"reason": "below_score_floor"})
        return reply_update(state, fixed_reply(locale, "not_found"), decided)
    if asks_to_recall_an_empty_conversation(state):
        decided = event("answer", "decide", None, {"reason": "no_earlier_messages"})
        reply = nothing_earlier_reply(locale, state.get("facts", {}), state.get("topics", []))
        return reply_update(state, reply, decided)
    return None


def asks_to_recall_an_empty_conversation(state) -> bool:
    """A question about this conversation when nothing else was asked in it yet."""
    return asks_to_recall(state) and not earlier_questions(state)


def asks_to_recall(state) -> bool:
    return state.get("route_reason") == guardrails.RECALL_REASON


def earlier_questions(state) -> list[str]:
    """What the customer asked before this question, oldest first, in whichever channel of the session.
    Questions about the conversation itself are left out: they are not a topic to recall."""
    return [message.content for message in earlier_question_messages(state)]


def earlier_question_messages(state) -> list:
    asked = [message for message in state["messages"][:-1] if message.type == "human"]
    return [message for message in asked if not is_recall_question(message.content)][-HISTORY_WINDOW:]


def asked_with_channel(message, locale: str | None) -> str:
    """no WhatsApp: «Which coat size should I order?»; no channel for questions asked before 20/12.
    The channel comes first and in the screen language: written after the question gpt-4o-mini left it out
    14 times in 18, and written in English it translated it word by word («na Mira chat») (20/12)."""
    where = channel_phrase(locale, message.additional_kwargs.get(CHANNEL_KEY))
    return f"{where}: «{message.content}»" if where else f"«{message.content}»"


def history_for_answer(state) -> list:
    """The conversation the LLM reads. For a question about the conversation, earlier questions about it and
    their replies are left out: the model copied an old «nothing earlier yet» instead of naming what came after."""
    messages = state["messages"]
    if not asks_to_recall(state):
        return messages
    kept, skip_reply = [], False
    for message in messages[:-1]:
        if message.type == "human":
            skip_reply = is_recall_question(message.content)
        if not skip_reply:
            kept.append(message)
    return [*kept, messages[-1]]


def is_recall_question(text: str) -> bool:
    return guardrails.route_by_rules(text)[1] == guardrails.RECALL_REASON


def nothing_earlier_reply(locale: str | None, facts: dict[str, str], topics: list[dict]) -> str:
    """Says the conversation just started (with the topics of earlier visits, if any), then the saved preferences."""
    opening = earlier_visits_sentence(locale, topics) if topics else fixed_reply(locale, "nothing_earlier")
    sentences = [opening, saved_facts_sentence(locale, facts)]
    return " ".join(sentence for sentence in sentences if sentence)


def route_by_rules(text: str) -> tuple[str | None, str]:
    if policy.is_forget_request(text):
        return Route.FORGET, "forget_request"
    return guardrails.route_by_rules(text)


def skip_reason(route: str, text: str) -> str | None:
    """Why no fact is extracted this turn, or None to extract."""
    if route in (Route.REFUSE, Route.FORGET):
        return f"{route}_route"
    if not policy.should_extract(text):
        return "no_preference_cue"
    return None


def last_user_text(state) -> str:
    """The latest HUMAN message: facts must never come from the AI's own words."""
    return next(message.content for message in reversed(state["messages"]) if message.type == "human")


def today() -> str:
    """The day a topic is noted on, in UTC like every date in Atlas: 2026-12-19."""
    return datetime.now(timezone.utc).date().isoformat()


def channels_of(topics: list[dict]) -> list[str]:
    """The known channels the loaded topics were asked in, for the screen to say where a memory came from."""
    return sorted({entry["channel"] for entry in topics if entry.get("channel", Channel.UNKNOWN) != Channel.UNKNOWN})


def origin_of(config: RunnableConfig) -> Origin:
    """The conversation and the channel of this turn, as the server session set them."""
    configurable = config["configurable"]
    return Origin(configurable["thread_id"], known_channel(configurable.get("channel")))


def memory_owner(state, config: RunnableConfig) -> MemoryOwner:
    """The customer's facts as this visitor sees them; the server session sets the visitor, never the message."""
    return MemoryOwner.of(state["customer"], config["configurable"].get("visitor_id"))


def reply_update(state, reply: str, *events: dict) -> dict:
    """The state update of a node that ends the turn with a reply."""
    return {"reply": reply, "messages": [AIMessage(reply)], "trace": state["trace"] + list(events)}


def memory_event(decision: policy.Decision, operation: str, channel: str) -> dict:
    """Accepted facts go to the store; rejected ones only to the audit log. Both say the channel they came from."""
    collection = db.MEMORIES if decision.accepted else db.MEMORY_AUDIT
    kind = "decide" if operation == "unchanged" else "write"
    detail = {"type": decision.type, "value": decision.value, "op": operation, "reason": decision.reason}
    detail["channel"] = channel
    return event("memory_policy", kind, collection, detail)


def last_status_change(order: dict) -> str:
    """When the order last moved on its own (the Atlas Trigger signs its steps with "by").

    Seeded orders carry no "by", so their context, and the replay keys built from it, stay the same.
    """
    history = order.get("statusHistory") or []
    step = history[-1] if history else {}
    if not step.get("by"):
        return ""
    return f", status_changed={step['at']:%Y-%m-%d %H:%M} UTC by {step['by']}"


# The orders come newest first (orders_lookup sorts by placedAt). Without this line the model took the order
# that had a shipment as "my last order", not the one just bought in the store.
LATEST_ORDER_NOTE = "Orders, newest first: the first one is the customer's latest order."


def most_relevant_first(facts: dict[str, str], relevant: list[RelevantFact]) -> dict[str, str]:
    """The same facts, reordered: the LLM reads the ones related to the question before the rest.
    The prompt line keeps its words, so replay recordings (semantic retrieval off) still match."""
    first = [fact.key for fact in relevant if fact.key in facts]
    return {key: facts[key] for key in first + [key for key in facts if key not in first]}


def recall_event(namespace: str, recall: Recall) -> dict:
    """The Atlas I/O row of the semantic retrieval: $vectorSearch on agent_memories, or why it did not run."""
    detail = {
        "stage": "$vectorSearch",
        "index": MEMORY_VECTOR_INDEX,
        "filter": {"namespace_prefix": namespace},
        "semantic": recall.status,
        "hits": [{"key": fact.key, "score": fact.score} for fact in recall.facts],
    }
    if recall.embedding_model:  # the path on the screen marks the step that called Voyage AI
        detail["embedding_provider"] = EMBEDDING_PROVIDER
        detail["embedding_model"] = recall.embedding_model
    read = event("load_memory", "read", db.MEMORIES, detail)
    read["ms"] = recall.ms
    return read


# Without this line the model, asked "what were we talking about?" in a new session, answered
# "we discussed your preferences and order details" (seen on the VPS, 19/12): it took the CONTEXT for a past chat.
NEW_CONVERSATION_NOTE = "This is a new conversation: no message came before the customer's question."
EARLIER_QUESTIONS_NOTE = "Earlier questions of the customer in this conversation, oldest first: "


def context_block(state) -> str:
    """What the LLM sees besides the conversation: facts, numbered sources, orders."""
    customer = state["customer"]
    name = customer.get("displayName", customer["_id"])
    lines = [f"Customer: {name}, region: {customer['region']}, tier: {customer['tier']}"]
    if channel_words(state.get("channel")):
        lines.append(f"Channel of this question: {channel_words(state['channel'])}")
    if len(state.get("messages", [])) == 1:
        lines.append(NEW_CONVERSATION_NOTE)
    if state.get("facts"):
        lines.append("Saved preferences: " + ", ".join(f"{key}={value}" for key, value in state["facts"].items()))
    if asks_to_recall(state) and earlier_questions(state):
        asked = [asked_with_channel(message, state.get("locale")) for message in earlier_question_messages(state)]
        lines.append(EARLIER_QUESTIONS_NOTE + "; ".join(asked))
    if state.get("topics"):
        lines.append("Earlier topics of this customer, this and previous visits: " + context_line(state["topics"]))
    if state.get("saved_now"):
        lines.append("Saved in this turn: " + ", ".join(f"{key}={value}" for key, value in state["saved_now"].items()))
    for number, chunk in enumerate(state.get("context", []), start=1):
        lines.append(f"[{number}] {chunk['source']} - {chunk['section']}: {chunk['text']}")
    if len(state.get("orders", [])) > 1:
        lines.append(LATEST_ORDER_NOTE)
    for order in state.get("orders", []):
        lines.append(
            f"Order {order['_id']}: status={order['status']}, placed={order['placedAt']:%Y-%m-%d}, "
            f"items={[item['name'] for item in order['items']]}, shipment={order.get('shipment')}"
            f"{last_status_change(order)}"
        )
    if state["route"] == Route.ORDERS and not state.get("orders"):
        lines.append("No order found for this customer with that reference.")
    return "\n".join(lines)
