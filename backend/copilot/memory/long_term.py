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
"""

import time
from dataclasses import dataclass
from datetime import datetime, timezone

from langgraph.store.mongodb import MongoDBStore
from pymongo.database import Database

from copilot import db
from copilot.memory.topics import RECENT_TOPICS, Topic, same_topic, with_topic
from copilot.tracing import elapsed_ms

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
class Forgotten:
    count: int  # facts deleted; the recent topics go with them without being counted
    store_ms: float  # search + deletes in agent_memories
    audit_ms: float  # inserts in memory_audit


class LongTermMemory:
    def __init__(self, database: Database):
        # Indexes (unique namespace+key, TTL on updated_at) are created by
        # scripts/create_indexes.py with the admin user, not here.
        self.store = MongoDBStore(collection=database[db.MEMORIES])
        self.audit = database[db.MEMORY_AUDIT]

    def load(self, owner: MemoryOwner) -> dict[str, str]:
        """The owner's facts: {type: value}. The recent topics are read with recent_topics."""
        items = self.store.search(owner.namespace(), limit=FACTS_LIMIT)
        return {item.key: item.value["value"] for item in items if item.key != RECENT_TOPICS}

    def recent_topics(self, owner: MemoryOwner) -> list[dict]:
        """The owner's latest topics, newest first: [{topic, ref, count, last}]."""
        item = self.store.get(owner.namespace(), RECENT_TOPICS)
        return item.value["value"] if item else []

    def note_topic(self, owner: MemoryOwner, topic: Topic, day: str, thread_id: str) -> str:
        """Counts one more question on `topic`. Returns create (first time, audited) | update."""
        topics = self.recent_topics(owner)
        first_time = not any(same_topic(entry, topic) for entry in topics)
        noted = {"value": with_topic(topics, topic, day), "source_thread": thread_id}
        self.store.put(owner.namespace(), RECENT_TOPICS, noted)
        if not first_time:
            return "update"
        after = f"{topic.name} {topic.ref}" if topic.ref else topic.name
        self.write_audit(AuditEntry("create", owner.namespace(), RECENT_TOPICS, None, after, "episode", thread_id))
        return "create"

    def remember(self, owner: MemoryOwner, fact_type: str, value: str, thread_id: str) -> str:
        """Returns the operation: create | supersede | unchanged."""
        facts_namespace = owner.namespace()
        current = self.store.get(facts_namespace, fact_type)
        before = current.value["value"] if current else None
        if before == value:
            return "unchanged"
        self.store.put(facts_namespace, fact_type, {"value": value, "source_thread": thread_id})
        operation = "supersede" if current else "create"
        self.write_audit(AuditEntry(operation, facts_namespace, fact_type, before, value, "allowed", thread_id))
        return operation

    def dated(self, owner: MemoryOwner) -> list[tuple[str, str, datetime]]:
        """Each fact with when it was last said, newest first (the account page lists them)."""
        items = self.store.search(owner.namespace(), limit=FACTS_LIMIT)
        rows = [(item.key, item.value["value"], item.updated_at) for item in items if item.key != RECENT_TOPICS]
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
        facts = sum(1 for item in items if item.key != RECENT_TOPICS)  # the reply counts preferences only
        return Forgotten(count=facts, store_ms=round(store_ms, 1), audit_ms=round(audit_ms, 1))

    def reject(self, owner: MemoryOwner, fact_type: str, value: str, reason: str, thread_id: str) -> None:
        self.write_audit(AuditEntry("reject", owner.namespace(), fact_type, None, value, reason, thread_id))

    def write_audit(self, entry: AuditEntry) -> None:
        self.audit.insert_one(entry.document())
