"""Every index of the demo, as data. scripts/create_indexes.py applies them.

Each entry says which query it serves, so the DBA question "why this index?"
has an answer next to the definition. The checkpointer and the store also
create their own key indexes (see scripts/create_indexes.py).
"""

from pymongo import ASCENDING, DESCENDING

from copilot import db
from copilot.store import ANALYZER, PRODUCTS_TEXT_INDEX, PRODUCTS_VECTOR_INDEX

# (collection, keys, options, query it serves)
REGULAR_INDEXES = [
    (db.CUSTOMERS, [("tenantId", ASCENDING), ("region", ASCENDING)], {}, "customers of a tenant by region"),
    (db.PRODUCTS, [("category", ASCENDING)], {}, "catalog by category"),
    (db.PRODUCTS, [("variants.sku", ASCENDING)], {}, "product that owns a SKU (multikey)"),
    (
        db.INVENTORY,
        [("sku", ASCENDING), ("warehouse", ASCENDING)],
        {"unique": True},
        "one stock row per SKU and warehouse",
    ),
    (db.INVENTORY, [("region", ASCENDING), ("sku", ASCENDING)], {}, "stock of a SKU in a region"),
    (
        db.INVENTORY,
        [("productId", ASCENDING), ("region", ASCENDING)],
        {},
        "store: stock of each search result in the shopper's region ($lookup)",
    ),
    (db.ORDERS, [("customerId", ASCENDING), ("placedAt", DESCENDING)], {}, "a customer's latest orders (order tool)"),
    (
        db.ORDERS,
        [("region", ASCENDING), ("status", ASCENDING), ("placedAt", DESCENDING)],
        {},
        "operations view: orders by region and status",
    ),
    (
        db.ORDERS,
        [("source", ASCENDING), ("status", ASCENDING), ("updatedAt", ASCENDING)],
        {"partialFilterExpression": {"source": db.LIVE_DEMO}},
        "order-status Trigger: live-demo orders due for their next step (atlas/triggers)",
    ),
    (db.SHIPMENTS, [("orderId", ASCENDING)], {}, "shipment of an order"),
    (db.SHIPMENTS, [("status", ASCENDING), ("eta", ASCENDING)], {}, "late shipments"),
    (db.CHECKOUT_EVENTS, [("type", ASCENDING), ("at", DESCENDING)], {}, "Atlas Charts: funnel steps per day"),
    (db.CHECKOUT_EVENTS, [("sessionId", ASCENDING), ("at", ASCENDING)], {}, "one shopper's steps, in order"),
    (
        db.RESTOCK_REQUESTS,
        [("sku", ASCENDING), ("region", ASCENDING), ("status", ASCENDING)],
        {},
        "Avise-me: who waits for a variant that came back (live feed)",
    ),
    (
        db.RESTOCK_REQUESTS,
        [("customerId", ASCENDING), ("productId", ASCENDING)],
        {},
        "Avise-me: a shopper's requests on the product page",
    ),
    (db.PRODUCT_REPORTS, [("reason", ASCENDING), ("at", DESCENDING)], {}, "Atlas Charts: reports by reason"),
    (
        db.FAVORITES,
        [("customerId", ASCENDING), ("savedAt", DESCENDING)],
        {},
        "Favoritos: a shopper's list, newest first",
    ),
]

SECONDS_PER_DAY = 24 * 3600


def memory_indexes(short_term_ttl_days: int, long_term_ttl_days: int) -> list:
    """Retention lives in TTL indexes: MongoDB deletes expired documents itself."""
    return [
        (
            db.CHECKPOINTS,
            [("created_at", ASCENDING)],
            {"expireAfterSeconds": short_term_ttl_days * SECONDS_PER_DAY},
            f"short-term memory expires after {short_term_ttl_days} days",
        ),
        (
            db.CHECKPOINT_WRITES,
            [("created_at", ASCENDING)],
            {"expireAfterSeconds": short_term_ttl_days * SECONDS_PER_DAY},
            f"pending writes expire with their checkpoint ({short_term_ttl_days} days)",
        ),
        (
            db.MEMORIES,
            [("updated_at", ASCENDING)],
            {"expireAfterSeconds": long_term_ttl_days * SECONDS_PER_DAY},
            f"a fact not confirmed for {long_term_ttl_days} days expires",
        ),
        (db.MEMORY_AUDIT, [("namespace", ASCENDING), ("ts", DESCENDING)], {}, "audit history of one customer"),
    ]


def trace_indexes(ttl_days: int) -> list:
    """agent_traces: the TTL index also serves "latest traces" and time windows in Atlas Charts."""
    return [
        (
            db.AGENT_TRACES,
            [("at", ASCENDING)],
            {"expireAfterSeconds": ttl_days * SECONDS_PER_DAY},
            f"a trace expires after {ttl_days} days",
        ),
        (
            db.AGENT_TRACES,
            [("sessionId", ASCENDING), ("at", DESCENDING)],
            {},
            "Atlas I/O: latest questions of a session",
        ),
        (db.AGENT_TRACES, [("customerId", ASCENDING), ("at", DESCENDING)], {}, "support agent: a customer's history"),
    ]


KNOWLEDGE_VECTOR_INDEX = "knowledge_vector"
KNOWLEDGE_TEXT_INDEX = "knowledge_text"


def search_indexes(dimensions: int) -> list[dict]:
    """Atlas Vector Search and Atlas Search definitions on knowledge_documents."""
    return [
        {
            "name": KNOWLEDGE_VECTOR_INDEX,
            "type": "vectorSearch",
            "definition": {
                "fields": [
                    {"type": "vector", "path": "embedding", "numDimensions": dimensions, "similarity": "cosine"},
                    # Filter fields: $vectorSearch can pre-filter only on fields declared here.
                    {"type": "filter", "path": "tenantId"},
                    {"type": "filter", "path": "region"},
                    {"type": "filter", "path": "topic"},
                    {"type": "filter", "path": "docType"},
                    {"type": "filter", "path": "locale"},
                ]
            },
        },
        {
            # Full-text index: used only for the $search vs $vectorSearch vs $rankFusion scene.
            "name": KNOWLEDGE_TEXT_INDEX,
            "type": "search",
            "definition": {
                "mappings": {
                    "dynamic": False,
                    "fields": {
                        "text": {"type": "string"},
                        "section": {"type": "string"},
                        "source": {"type": "string"},
                        "tenantId": {"type": "token"},
                        "region": {"type": "token"},
                    },
                }
            },
        },
    ]


def store_search_indexes(dimensions: int) -> list[dict]:
    """Atlas Search and Vector Search definitions on products (the store window, copilot/store.py)."""
    token = {"type": "token"}

    def text(analyzer: str) -> dict:
        return {"type": "string", "analyzer": analyzer}

    def localized(analyzer: str) -> dict:
        return {"type": "document", "fields": {"name": text(analyzer), "description": text(analyzer)}}

    return [
        {
            "name": PRODUCTS_TEXT_INDEX,
            "type": "search",
            "definition": {
                "mappings": {
                    "dynamic": False,
                    "fields": {
                        "name": text(ANALYZER["en"]),
                        "description": text(ANALYZER["en"]),
                        "locales": {
                            "type": "document",
                            "fields": {"pt": localized(ANALYZER["pt"]), "es": localized(ANALYZER["es"])},
                        },
                        "tenantId": token,
                        "regionAvailability": token,
                        "category": token,
                        "attributes": {
                            "type": "document",
                            "fields": {"material": token, "waterproof": {"type": "boolean"}},
                        },
                        "variants": {
                            "type": "document",
                            "fields": {"color": token, "size": token, "price": {"type": "number"}},
                        },
                    },
                }
            },
        },
        {
            "name": PRODUCTS_VECTOR_INDEX,
            "type": "vectorSearch",
            "definition": {
                "fields": [
                    {"type": "vector", "path": "embedding", "numDimensions": dimensions, "similarity": "cosine"},
                    *(
                        {"type": "filter", "path": path}
                        for path in [
                            "_id",
                            "tenantId",
                            "regionAvailability",
                            "category",
                            "attributes.material",
                            "attributes.waterproof",
                            "variants.color",
                            "variants.size",
                            "variants.price",
                        ]
                    ),
                ]
            },
        },
    ]
