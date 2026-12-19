"""MongoDB connection helpers and the collection names used by the demo."""

from collections.abc import Sequence

from pymongo import MongoClient

from copilot.config import DbUser, Settings

# Retail domain (seeded with synthetic data).
CUSTOMERS = "customers"
PRODUCTS = "products"
INVENTORY = "inventory"
ORDERS = "orders"
SHIPMENTS = "shipments"
# Store analytics for Atlas Charts (synthetic): ratings, marketing spend, exchange rates.
REVIEWS = "reviews"
MARKETING_SPEND = "marketing_spend"
FX_RATES = "fx_rates"
RETAIL_COLLECTIONS = [CUSTOMERS, PRODUCTS, INVENTORY, ORDERS, SHIPMENTS, REVIEWS, MARKETING_SPEND, FX_RATES]
# Orders created during the demo carry this source; only they move on their own (TRG-01 Trigger).
LIVE_DEMO = "live-demo"
# Knowledge base for Atlas Vector Search.
KNOWLEDGE = "knowledge_documents"
# Agent memory (written by the API with the copilot_app user).
CHECKPOINTS = "short_term_memory"  # LangGraph MongoDBSaver: one document per checkpoint
CHECKPOINT_WRITES = "checkpoint_writes"  # MongoDBSaver: pending writes of each step
MEMORIES = "agent_memories"  # LangGraph MongoDBStore: one document per fact
MEMORY_AUDIT = "memory_audit"  # append-only log of every memory decision
# Observability (DIF-09): one document per question, written by the API (insert only).
AGENT_TRACES = "agent_traces"
# Live purchase (DIF-10): one document per shopper step, written by checkout_app (insert only).
CHECKOUT_EVENTS = "checkout_events"
# What shoppers tell the store (copilot/store_feedback.py), written by checkout_app.
RESTOCK_REQUESTS = "restock_requests"  # «Avise-me quando chegar»: one per shopper and sold-out variant
PRODUCT_REPORTS = "product_reports"  # «Relatar um problema com este produto»: append-only
STORE_FEEDBACK = [RESTOCK_REQUESTS, PRODUCT_REPORTS]  # followed live on the projector
FAVORITES = "favorites"  # the heart on a product: one per shopper and product (copilot/favorites.py)
SHOPPER_WRITES = STORE_FEEDBACK + [FAVORITES]  # what the audience writes; the Reset demo removes it
# Daily channel summary for ROAS and CAC in Atlas Charts (synthetic, built by make seed).
CHANNEL_DAILY = "channel_daily"

# How long an operation waits for a usable member. A planned failover (Atlas "Test Resilience")
# elects in about 5 s; a crashed primary is noticed only after the 10 s election timeout of the
# replica set, so 15 s lets a read or write wait for the new primary instead of failing (measured
# on a local 3-member replica set: with 8 s, one read was lost to a crash; see docs/falha-ao-vivo.md).
SERVER_SELECTION_TIMEOUT_MS = 15000


def connect(settings: Settings, user: DbUser, listeners: Sequence = ()) -> MongoClient:
    """Open a client for one database user.

    Host, user name and password go to the driver as separate arguments, so no
    connection string with the password inside is ever built, logged or encoded.
    Retryable reads and writes are the driver's default; they are set here on purpose,
    because they are what keeps the agent answering while Atlas elects a new primary.
    listeners: pymongo event listeners, e.g. copilot.cluster.PrimaryWatch.
    """
    if not settings.mongodb_host:
        raise RuntimeError("MONGODB_HOST is not set in .env (cluster address, without user or password)")
    if user.password is None:
        raise RuntimeError(f"No password for {user.username}: run make secret NAME={user.secret_name}")
    return MongoClient(
        host=settings.mongodb_host,
        username=user.username,
        password=user.password.get_secret_value(),
        authSource="admin",
        appname=f"retail-copilot-{user.label}",
        serverSelectionTimeoutMS=SERVER_SELECTION_TIMEOUT_MS,
        retryWrites=True,
        retryReads=True,
        event_listeners=list(listeners),
        tz_aware=True,
    )
