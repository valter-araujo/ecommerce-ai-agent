"""Long-term memory: facts per customer in MongoDBStore, plus an audit trail.

namespace = (tenantId, customerId, "facts"), key = fact type. One key holds one
value, so a new value for the same key supersedes the old one.
"""

from datetime import datetime, timezone

from langgraph.store.mongodb import MongoDBStore
from pymongo.database import Database

from copilot import db


def namespace(customer: dict) -> tuple[str, str, str]:
    return (customer["tenantId"], customer["_id"], "facts")


class LongTermMemory:
    def __init__(self, database: Database):
        # Indexes (unique namespace+key, TTL on updated_at) are created by
        # scripts/create_indexes.py with the admin user, not here.
        self.store = MongoDBStore(collection=database[db.MEMORIES])
        self.audit = database[db.MEMORY_AUDIT]

    def load(self, customer: dict) -> dict[str, str]:
        return {item.key: item.value["value"] for item in self.store.search(namespace(customer), limit=20)}

    def remember(self, customer: dict, fact_type: str, value: str, thread_id: str) -> str:
        """Returns the operation: create | supersede | unchanged."""
        ns = namespace(customer)
        current = self.store.get(ns, fact_type)
        before = current.value["value"] if current else None
        if before == value:
            return "unchanged"
        self.store.put(ns, fact_type, {"value": value, "source_thread": thread_id})
        op = "supersede" if current else "create"
        self.write_audit(op, ns, fact_type, before, value, "allowed", thread_id)
        return op

    def forget_all(self, customer: dict, thread_id: str) -> int:
        ns = namespace(customer)
        items = self.store.search(ns, limit=100)
        for item in items:
            self.store.delete(ns, item.key)
            self.write_audit("delete", ns, item.key, item.value["value"], None, "user_request", thread_id)
        return len(items)

    def reject(self, customer: dict, fact_type: str, value: str, reason: str, thread_id: str) -> None:
        self.write_audit("reject", namespace(customer), fact_type, None, value, reason, thread_id)

    def write_audit(self, op, ns, key, before, after, reason, thread_id) -> None:
        self.audit.insert_one({"ts": datetime.now(timezone.utc), "op": op, "namespace": "/".join(ns), "key": key,
                               "before": before, "after": after, "reason": reason, "threadId": thread_id})
