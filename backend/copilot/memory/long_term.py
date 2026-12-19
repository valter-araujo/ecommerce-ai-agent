"""Long-term memory: facts per customer in MongoDBStore, plus an audit trail.

Each visitor who picks a demo customer (phone via QR Code, WhatsApp) has facts of their own,
so two people playing Ana never see each other's preferences; the projector keeps the
customer's own facts.

namespace = (tenantId, customerId, "facts") for the projector,
            (tenantId, customerId, "visitors", visitorId, "facts") for one visitor;
key = fact type. One key holds one value, so a new value for the same key supersedes the old one.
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
from copilot.memory.semantic import TEXT_FIELD, fact_text, memory_index_config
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


@dataclass
class AuditEntry:
    """One memory decision, as written to memory_audit (insert only)."""

    op: str  # create | supersede | delete | reject
    namespace: tuple[str, ...]
    key: str
    before: str | None
    after: str | None
    reason: str
    thread_id: str

    def document(self) -> dict:
        return {
            "ts": datetime.now(timezone.utc),
            "op": self.op,
            "namespace": "/".join(self.namespace),
            "key": self.key,
            "before": self.before,
            "after": self.after,
            "reason": self.reason,
            "threadId": self.thread_id,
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
    count: int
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
        return {item.key: item.value["value"] for item in self.store.search(owner.namespace(), limit=FACTS_LIMIT)}

    def recall(self, owner: MemoryOwner, question: str, limit: int) -> Recall:
        """The owner's facts closest in meaning to the question ($vectorSearch on agent_memories)."""
        if self.semantic is None:
            return Recall([], self.semantic_status, 0.0)
        started = time.perf_counter()
        try:
            items = self.semantic.search(owner.namespace(), query=question, limit=limit)
        except Exception as error:  # Voyage or Atlas Search down: the turn goes on with the listed facts
            log.warning("semantic recall failed: %s", type(error).__name__)
            return Recall([], f"off: {type(error).__name__}", elapsed_ms(started))
        facts = [RelevantFact(item.key, item.value["value"], round(item.score, 3)) for item in items]
        return Recall(facts, "on", elapsed_ms(started), self.embedding_model)

    def remember(self, owner: MemoryOwner, fact_type: str, value: str, thread_id: str) -> str:
        """Returns the operation: create | supersede | unchanged."""
        facts_namespace = owner.namespace()
        current = self.store.get(facts_namespace, fact_type)
        before = current.value["value"] if current else None
        if before == value:
            return "unchanged"
        self.save(facts_namespace, fact_type, {"value": value, "source_thread": thread_id})
        operation = "supersede" if current else "create"
        self.write_audit(AuditEntry(operation, facts_namespace, fact_type, before, value, "allowed", thread_id))
        return operation

    def save(self, facts_namespace: tuple[str, ...], fact_type: str, fact: dict) -> None:
        """Embeds the fact when semantic retrieval is on; if that fails the fact is still saved, unembedded."""
        if self.semantic is not None:
            try:
                self.semantic.put(facts_namespace, fact_type, {**fact, TEXT_FIELD: fact_text(fact_type, fact["value"])})
                return
            except Exception as error:  # Voyage down: keep the fact, lose only its vector
                log.warning("fact saved without embedding: %s", type(error).__name__)
        self.store.put(facts_namespace, fact_type, fact)

    def dated(self, owner: MemoryOwner) -> list[tuple[str, str, datetime]]:
        """Each fact with when it was last said, newest first (the account page lists them)."""
        items = self.store.search(owner.namespace(), limit=FACTS_LIMIT)
        rows = [(item.key, item.value["value"], item.updated_at) for item in items]
        return sorted(rows, key=lambda row: row[2], reverse=True)

    def forget(self, owner: MemoryOwner, fact_type: str, thread_id: str) -> bool:
        """Deletes one fact of the owner, audited as the user's request; False when there was none."""
        facts_namespace = owner.namespace()
        current = self.store.get(facts_namespace, fact_type)
        if current is None:
            return False
        self.store.delete(facts_namespace, fact_type)
        self.write_audit(
            AuditEntry("delete", facts_namespace, fact_type, current.value["value"], None, "user_request", thread_id)
        )
        return True

    def forget_all(self, owner: MemoryOwner, thread_id: str) -> "Forgotten":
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
                AuditEntry("delete", facts_namespace, item.key, item.value["value"], None, "user_request", thread_id)
            )
            audit_ms += elapsed_ms(started)
        return Forgotten(count=len(items), store_ms=round(store_ms, 1), audit_ms=round(audit_ms, 1))

    def reject(self, owner: MemoryOwner, fact_type: str, value: str, reason: str, thread_id: str) -> None:
        self.write_audit(AuditEntry("reject", owner.namespace(), fact_type, None, value, reason, thread_id))

    def write_audit(self, entry: AuditEntry) -> None:
        self.audit.insert_one(entry.document())


def semantic_store(collection, embeddings: Embeddings | None, dimensions: int) -> tuple[MongoDBStore | None, str]:
    """A second MongoDBStore on the same collection, with the vector index config; (None, reason) when off.

    The package lists the collection's search indexes on start (copilot_app needs listSearchIndexes);
    without the index it would try to create it, which only seed_admin may do.
    """
    if embeddings is None:
        return None, "off: no Voyage key"
    try:
        store = MongoDBStore(collection=collection, index_config=memory_index_config(embeddings, dimensions))
    except PyMongoError as error:
        log.warning("semantic recall off: %s", error)
        return None, f"off: {type(error).__name__}"
    return store, "on"
