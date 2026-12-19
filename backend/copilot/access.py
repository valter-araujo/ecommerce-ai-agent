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
        # listSearchIndexes: MongoDBStore checks the vector index exists on start (semantic recall, Voyage).
        db.MEMORIES: READ_WRITE | {"listSearchIndexes"},
        db.MEMORY_AUDIT: {"insert"},
        db.AGENT_TRACES: {"insert", "find"},
    },
    "must_not_write": db.RETAIL_COLLECTIONS + [db.KNOWLEDGE, db.CHECKOUT_EVENTS] + db.SHOPPER_WRITES,
}

# retail_ro: resolves the session's customer and looks up orders and shipments; follows
# orders and inventory with change streams for the projector (DIF-10); reads the catalog for the
# store window ($search, $vectorSearch, $rankFusion on products, stock from inventory); follows the
# shoppers' restock requests and product reports for the operations panel. Read-only.
RETAIL_RO = {
    "needs": {
        db.CUSTOMERS: {"find"},
        db.PRODUCTS: {"find"},
        db.ORDERS: {"find", "changeStream"},
        db.SHIPMENTS: {"find"},
        db.INVENTORY: {"find", "changeStream"},
        db.RESTOCK_REQUESTS: {"find", "changeStream"},
        db.PRODUCT_REPORTS: {"find", "changeStream"},
    },
    "must_not_write": db.RETAIL_COLLECTIONS
    + [db.KNOWLEDGE, db.CHECKOUT_EVENTS]
    + db.SHOPPER_WRITES
    + MEMORY
    + [db.MEMORY_AUDIT, db.AGENT_TRACES],
}

# checkout_app: the live purchase only (DIF-10). One transaction takes one unit of stock and
# writes the order; every shopper step is appended to checkout_events. It cannot change or
# delete an order, nor read customers, memory or the agent's data. It also keeps what shoppers tell
# the store: restock requests (asked, asked again, cancelled), product reports (append-only) and
# favorites (saved, removed; insert only, so saving twice keeps the first).
CHECKOUT_APP = {
    "needs": {
        db.PRODUCTS: {"find"},
        db.INVENTORY: {"find", "update"},
        db.ORDERS: {"insert"},
        db.CHECKOUT_EVENTS: {"insert"},
        db.RESTOCK_REQUESTS: {"find", "insert", "update", "remove"},
        db.PRODUCT_REPORTS: {"insert"},
        db.FAVORITES: {"find", "insert", "remove"},
    },
    "must_not_write": [db.CUSTOMERS, db.PRODUCTS, db.SHIPMENTS, db.KNOWLEDGE]
    + MEMORY
    + [db.MEMORY_AUDIT, db.AGENT_TRACES],
}

# demo_reset: the "Reset demo" button of the projector (TRG-08). Deletes what the audience bought
# live (with the restock requests, product reports and favorites of the audience) and puts the stock and the
# rehearsal order back. Roles cannot filter by field, so the
# filter source="live-demo" lives in copilot/demo_reset.py; the API cannot use this user for
# anything else.
DEMO_RESET = {
    "needs": {
        db.ORDERS: {"find", "insert", "update", "remove"},
        db.SHIPMENTS: {"remove"},
        db.CHECKOUT_EVENTS: {"remove"},
        db.INVENTORY: {"insert", "update"},
        db.RESTOCK_REQUESTS: {"remove"},
        db.PRODUCT_REPORTS: {"remove"},
        db.FAVORITES: {"remove"},
    },
    "must_not_write": [db.CUSTOMERS, db.PRODUCTS, db.KNOWLEDGE] + MEMORY + [db.MEMORY_AUDIT, db.AGENT_TRACES],
}

# seed_admin: scripts only (seed, create_indexes, validation). Built-in roles readWrite and
# dbAdmin on the demo database, plus clusterMonitor on admin (read-only: rs.conf() and rs.status()
# from mongosh; Atlas custom roles do not accept replSetGetConfig alone). Never given to the API.
