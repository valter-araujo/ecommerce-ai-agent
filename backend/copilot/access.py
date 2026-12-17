"""The three database users, as data: what each one needs and must never do.

This file is the source of truth for the Atlas custom roles (README) and for
the least-privilege checks in scripts/check_env.py.
"""

from copilot import db

MEMORY = [db.CHECKPOINTS, db.CHECKPOINT_WRITES, db.MEMORIES]
READ_WRITE = {"find", "insert", "update", "remove", "listIndexes"}

# langgraph-checkpoint-mongodb 0.5.1 re-issues createIndexes for the TTL index
# on every start (its "already exists" test compares a list to a tuple), so the
# two checkpoint collections also need createIndex. It is a no-op once
# create_indexes.py has built the index.
CHECKPOINT_EXTRA = {"createIndex"}

# copilot_app: the API. Reads the knowledge base, keeps the agent's memory.
# memory_audit and agent_traces are append-only for it: no update or remove.
# find on agent_traces lets the screen reopen a trace; TTL deletes old traces, not the app.
COPILOT_APP = {
    "needs": {
        db.KNOWLEDGE: {"find"},
        db.CHECKPOINTS: READ_WRITE | CHECKPOINT_EXTRA,
        db.CHECKPOINT_WRITES: READ_WRITE | CHECKPOINT_EXTRA,
        db.MEMORIES: READ_WRITE,
        db.MEMORY_AUDIT: {"insert"},
        db.AGENT_TRACES: {"insert", "find"},
    },
    "must_not_write": db.RETAIL_COLLECTIONS + [db.KNOWLEDGE],
}

# retail_ro: resolves the session's customer and looks up orders and shipments.
RETAIL_RO = {
    "needs": {db.CUSTOMERS: {"find"}, db.ORDERS: {"find"}, db.SHIPMENTS: {"find"}},
    "must_not_write": db.RETAIL_COLLECTIONS + [db.KNOWLEDGE] + MEMORY + [db.MEMORY_AUDIT, db.AGENT_TRACES],
}

# seed_admin: scripts only (seed, create_indexes). Built-in roles readWrite and
# dbAdmin on the demo database. Never given to the API.
