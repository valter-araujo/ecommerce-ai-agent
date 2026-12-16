"""MongoDB connection helpers and the collection names used by the demo."""

from pydantic import SecretStr
from pymongo import MongoClient

# Retail domain (seeded with synthetic data).
CUSTOMERS = "customers"
PRODUCTS = "products"
INVENTORY = "inventory"
ORDERS = "orders"
SHIPMENTS = "shipments"
RETAIL_COLLECTIONS = [CUSTOMERS, PRODUCTS, INVENTORY, ORDERS, SHIPMENTS]
# Knowledge base for Atlas Vector Search.
KNOWLEDGE = "knowledge_documents"
# Agent memory (written by the API with the copilot_app user).
CHECKPOINTS = "short_term_memory"  # LangGraph MongoDBSaver: one document per checkpoint
CHECKPOINT_WRITES = "checkpoint_writes"  # MongoDBSaver: pending writes of each step
MEMORIES = "agent_memories"  # LangGraph MongoDBStore: one document per fact
MEMORY_AUDIT = "memory_audit"  # append-only log of every memory decision


def connect(uri: SecretStr | None, role: str) -> MongoClient:
    """Open a client for one database user. `role` names it in Atlas logs."""
    if uri is None:
        raise RuntimeError(f"Missing connection string for {role}. Fill it in .env")
    return MongoClient(
        uri.get_secret_value(),
        appname=f"retail-copilot-{role}",
        serverSelectionTimeoutMS=8000,
        tz_aware=True,
    )
