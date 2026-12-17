"""Long-term memory: facts per customer in MongoDBStore, plus an audit trail.

namespace = (tenantId, customerId, "facts"), key = fact type. One key holds one
value, so a new value for the same key supersedes the old one.
"""

import time
from dataclasses import dataclass
from datetime import datetime, timezone

from langgraph.store.mongodb import MongoDBStore
from pymongo.database import Database

from copilot import db
from copilot.tracing import elapsed_ms

# Upper bound when listing a customer's facts; the policy allows only a handful of types.
FACTS_LIMIT = 20


def namespace(customer: dict) -> tuple[str, str, str]:
    return (customer["tenantId"], customer["_id"], "facts")


@dataclass
class AuditEntry:
    """One memory decision, as written to memory_audit (insert only)."""

    op: str  # create | supersede | delete | reject
    namespace: tuple[str, str, str]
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
    count: int
    store_ms: float  # search + deletes in agent_memories
    audit_ms: float  # inserts in memory_audit


class LongTermMemory:
    def __init__(self, database: Database):
        # Indexes (unique namespace+key, TTL on updated_at) are created by
        # scripts/create_indexes.py with the admin user, not here.
        self.store = MongoDBStore(collection=database[db.MEMORIES])
        self.audit = database[db.MEMORY_AUDIT]

    def load(self, customer: dict) -> dict[str, str]:
        return {item.key: item.value["value"] for item in self.store.search(namespace(customer), limit=FACTS_LIMIT)}

    def remember(self, customer: dict, fact_type: str, value: str, thread_id: str) -> str:
        """Returns the operation: create | supersede | unchanged."""
        facts_namespace = namespace(customer)
        current = self.store.get(facts_namespace, fact_type)
        before = current.value["value"] if current else None
        if before == value:
            return "unchanged"
        self.store.put(facts_namespace, fact_type, {"value": value, "source_thread": thread_id})
        operation = "supersede" if current else "create"
        self.write_audit(AuditEntry(operation, facts_namespace, fact_type, before, value, "allowed", thread_id))
        return operation

    def forget_all(self, customer: dict, thread_id: str) -> "Forgotten":
        """Deletes every fact of the customer, auditing each one. Times the store and the audit apart,
        so each Atlas I/O row shows its own time."""
        facts_namespace = namespace(customer)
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

    def reject(self, customer: dict, fact_type: str, value: str, reason: str, thread_id: str) -> None:
        self.write_audit(AuditEntry("reject", namespace(customer), fact_type, None, value, reason, thread_id))

    def write_audit(self, entry: AuditEntry) -> None:
        self.audit.insert_one(entry.document())
