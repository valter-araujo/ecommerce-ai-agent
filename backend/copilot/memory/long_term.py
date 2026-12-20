"""Long-term memory: facts per customer in MongoDBStore, plus an audit trail.

Each visitor who picks a demo customer (phone via QR Code, WhatsApp) has facts of their own,
so two people playing Ana never see each other's preferences; the projector keeps the
customer's own facts.

namespace = (tenantId, customerId, "facts") for the projector,
            (tenantId, customerId, "visitors", visitorId, "facts") for one visitor;
key = fact type. One key holds one value, so a new value for the same key supersedes the old one.
The same namespace also keeps the customer's recent topics (key recent_topics, copilot.memory.topics):
episodic memory next to the facts, with the same TTL, deleted with them by "forget my preferences".
A search on the projector's namespace never reaches a visitor's: MongoDBStore matches the
namespace element by element.

With a Voyage key, each fact is also embedded when saved and the facts most related to the question
come first (semantic retrieval, copilot/memory/semantic.py). Without one, or if Voyage or the vector
index fails, the facts are only listed: the memory never stops the answer.
"""

import logging
import time
from dataclasses import dataclass
from datetime import datetime, timezone

from langchain_core.embeddings import Embeddings
from langgraph.store.mongodb import MongoDBStore
from pymongo.database import Database
from pymongo.errors import PyMongoError

from copilot import db
from copilot.memory.semantic import MEMORY_VECTOR_INDEX, TEXT_FIELD, fact_text, memory_index_config
from copilot.memory.topics import RECENT_TOPICS, Topic, same_topic, with_topic
from copilot.roles import Channel
from copilot.tracing import elapsed_ms

log = logging.getLogger(__name__)

# Upper bound when listing a customer's facts; the policy allows only a handful of types.
FACTS_LIMIT = 20


VISITORS = "visitors"


@dataclass(frozen=True)
class MemoryOwner:
    """Whose facts these are: a customer, as seen by one visitor or, with no visitor, by the projector."""

    tenant_id: str
    customer_id: str
    visitor_id: str | None = None

    @classmethod
    def of(cls, customer: dict, visitor_id: str | None = None) -> "MemoryOwner":
        return cls(customer["tenantId"], customer["_id"], visitor_id)

    def namespace(self) -> tuple[str, ...]:
        if self.visitor_id is None:
            return (self.tenant_id, self.customer_id, "facts")
        return (self.tenant_id, self.customer_id, VISITORS, self.visitor_id, "facts")


@dataclass(frozen=True)
class Origin:
    """Where a memory write came from: the conversation (customer:session) and the channel of the question.
    One memory per customer serves every channel; the channel says where each fact and topic was said."""

    thread_id: str
    channel: str = Channel.UNKNOWN


@dataclass
class AuditEntry:
    """One memory decision, as written to memory_audit (insert only)."""

    op: str  # create | supersede | delete | reject
    namespace: tuple[str, ...]
    key: str
    before: str | None
    after: str | None
    reason: str
    origin: Origin

    def document(self) -> dict:
        return {
            "ts": datetime.now(timezone.utc),
            "op": self.op,
            "namespace": "/".join(self.namespace),
            "key": self.key,
            "before": self.before,
            "after": self.after,
            "reason": self.reason,
            "threadId": self.origin.thread_id,
            "channel": self.origin.channel,
        }


@dataclass(frozen=True)
class RelevantFact:
    key: str
    value: str
    score: float  # vectorSearchScore: cosine mapped to 0..1


@dataclass(frozen=True)
class Recall:
    """The facts related to one question, or why semantic retrieval did not run."""

    facts: list[RelevantFact]
    status: str  # on | off: <reason>
    ms: float  # the question's embedding (Voyage) plus $vectorSearch (Atlas)
    embedding_model: str | None = None  # what turned the question into a vector, when it ran


@dataclass(frozen=True)
class Forgotten:
    count: int  # facts deleted; the recent topics go with them without being counted
    store_ms: float  # search + deletes in agent_memories
    audit_ms: float  # inserts in memory_audit


class LongTermMemory:
    def __init__(self, database: Database, embeddings: Embeddings | None = None, dimensions: int = 0):
        # Indexes (unique namespace+key, TTL on updated_at, the vector index) are created by
        # scripts/create_indexes.py with the admin user, not here.
        collection = database[db.MEMORIES]
        self.store = MongoDBStore(collection=collection)
        self.audit = database[db.MEMORY_AUDIT]
        self.semantic, self.semantic_status = semantic_store(collection, embeddings, dimensions)
        self.embedding_model = getattr(embeddings, "model", None)

    @property
    def semantic_on(self) -> bool:
        return self.semantic is not None

    def load(self, owner: MemoryOwner) -> dict[str, str]:
        """The owner's facts: {type: value}. The recent topics are read with recent_topics."""
        items = self.store.search(owner.namespace(), limit=FACTS_LIMIT)
        return {item.key: item.value["value"] for item in items if item.key != RECENT_TOPICS}

    def recent_topics(self, owner: MemoryOwner) -> list[dict]:
        """The owner's latest topics, newest first: [{topic, ref, count, last}]."""
        item = self.store.get(owner.namespace(), RECENT_TOPICS)
        return item.value["value"] if item else []

    def note_topic(self, owner: MemoryOwner, topic: Topic, day: str, origin: Origin) -> str:
        """Counts one more question on `topic`. Returns create (first time, audited) | update."""
        topics = self.recent_topics(owner)
        first_time = not any(same_topic(entry, topic) for entry in topics)
        noted = {"value": with_topic(topics, topic, day, origin.channel), **source(origin)}
        self.store.put(owner.namespace(), RECENT_TOPICS, noted)
        if not first_time:
            return "update"
        after = f"{topic.name} {topic.ref}" if topic.ref else topic.name
        self.write_audit(AuditEntry("create", owner.namespace(), RECENT_TOPICS, None, after, "episode", origin))
        return "create"

    def recall(self, owner: MemoryOwner, question: str, limit: int) -> Recall:
        """The owner's facts closest in meaning to the question ($vectorSearch on agent_memories)."""
        if self.semantic is None:
            return Recall([], self.semantic_status, 0.0)
        started = time.perf_counter()
        try:
            items = self.semantic.search(owner.namespace(), query=question, limit=limit)
        except Exception as error:  # Voyage or Atlas Search down: the turn goes on with the listed facts
            log.warning("semantic recall failed (Voyage AI or Atlas Vector Search): %s", type(error).__name__)
            return Recall([], f"off: {type(error).__name__}", elapsed_ms(started))
        facts = [RelevantFact(item.key, item.value["value"], round(item.score, 3)) for item in items]
        return Recall(facts, "on", elapsed_ms(started), self.embedding_model)

    def remember(self, owner: MemoryOwner, fact_type: str, value: str, origin: Origin) -> str:
        """Returns the operation: create | supersede | unchanged."""
        facts_namespace = owner.namespace()
        current = self.store.get(facts_namespace, fact_type)
        before = current.value["value"] if current else None
        if before == value:
            return "unchanged"
        self.save(facts_namespace, fact_type, {"value": value, **source(origin)})
        operation = "supersede" if current else "create"
        self.write_audit(AuditEntry(operation, facts_namespace, fact_type, before, value, "allowed", origin))
        return operation

    def save(self, facts_namespace: tuple[str, ...], fact_type: str, fact: dict) -> None:
        """Embeds the fact when semantic retrieval is on; if that fails the fact is still saved, unembedded."""
        if self.semantic is not None:
            try:
                self.semantic.put(facts_namespace, fact_type, {**fact, TEXT_FIELD: fact_text(fact_type, fact["value"])})
                return
            except Exception as error:  # Voyage down: keep the fact, lose only its vector
                log.warning("fact saved without embedding (Voyage AI did not answer): %s", type(error).__name__)
        self.store.put(facts_namespace, fact_type, fact)

    def dated(self, owner: MemoryOwner) -> list[tuple[str, str, datetime]]:
        """Each fact with when it was last said, newest first (the account page lists them)."""
        items = self.store.search(owner.namespace(), limit=FACTS_LIMIT)
        rows = [(item.key, item.value["value"], item.updated_at) for item in items if item.key != RECENT_TOPICS]
        return sorted(rows, key=lambda row: row[2], reverse=True)

    def forget(self, owner: MemoryOwner, fact_type: str, origin: Origin) -> bool:
        """Deletes one fact of the owner, audited as the user's request; False when there was none."""
        facts_namespace = owner.namespace()
        current = self.store.get(facts_namespace, fact_type)
        if current is None:
            return False
        self.store.delete(facts_namespace, fact_type)
        self.write_audit(
            AuditEntry("delete", facts_namespace, fact_type, current.value["value"], None, "user_request", origin)
        )
        return True

    def forget_all(self, owner: MemoryOwner, origin: Origin) -> "Forgotten":
        """Deletes every fact of the owner (never another visitor's), auditing each one.
        Times the store and the audit apart, so each Atlas I/O row shows its own time."""
        facts_namespace = owner.namespace()
        store_ms = audit_ms = 0.0
        started = time.perf_counter()
        items = self.store.search(facts_namespace, limit=FACTS_LIMIT)
        store_ms += elapsed_ms(started)
        for item in items:
            started = time.perf_counter()
            self.store.delete(facts_namespace, item.key)
            store_ms += elapsed_ms(started)
            started = time.perf_counter()
            self.write_audit(
                AuditEntry("delete", facts_namespace, item.key, item.value["value"], None, "user_request", origin)
            )
            audit_ms += elapsed_ms(started)
        facts = sum(1 for item in items if item.key != RECENT_TOPICS)  # the reply counts preferences only
        return Forgotten(count=facts, store_ms=round(store_ms, 1), audit_ms=round(audit_ms, 1))

    def reject(self, owner: MemoryOwner, fact_type: str, value: str, reason: str, origin: Origin) -> None:
        self.write_audit(AuditEntry("reject", owner.namespace(), fact_type, None, value, reason, origin))

    def write_audit(self, entry: AuditEntry) -> None:
        self.audit.insert_one(entry.document())


def source(origin: Origin) -> dict:
    """The fields that say where a fact or the topics came from."""
    return {"source_thread": origin.thread_id, "channel": origin.channel}


def semantic_store(collection, embeddings: Embeddings | None, dimensions: int) -> tuple[MongoDBStore | None, str]:
    """A second MongoDBStore on the same collection, with the vector index config; (None, reason) when off."""
    if embeddings is None:
        return None, "off: no Voyage key"
    try:
        store = MongoDBStore(
            collection=IndexCreatedByAdmin(collection), index_config=memory_index_config(embeddings, dimensions)
        )
    except PyMongoError as error:
        log.warning("semantic recall off: %s", error)
        return None, f"off: {type(error).__name__}"
    return store, "on"


class IndexCreatedByAdmin:
    """agent_memories as the store sees it, except for one question it asks on start.

    MongoDBStore lists the collection's search indexes to create the vector index when it is missing.
    copilot_app may not create it (scripts/create_indexes.py does, as seed_admin), and Atlas M10 refuses
    $listSearchIndexes to a collection-level custom role, so the answer is the index make indexes created;
    make check runs a real $vectorSearch on it as copilot_app.
    """

    def __init__(self, collection):
        self._collection = collection

    def __getattr__(self, name):
        return getattr(self._collection, name)

    def list_search_indexes(self, *_, **__):
        return iter([{"name": MEMORY_VECTOR_INDEX}])
