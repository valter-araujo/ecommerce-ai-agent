"""Short-term memory: LangGraph checkpoints of each thread, stored in Atlas.

The thread id is built by the server as "<customerId>:<sessionId>". Every
graph step saves a checkpoint; a TTL index on created_at removes it after
SHORT_TERM_TTL_DAYS days.
"""

from langgraph.checkpoint.mongodb import MongoDBSaver
from pymongo import MongoClient

from copilot import db
from copilot.config import Settings
from copilot.indexes import SECONDS_PER_DAY


def build_checkpointer(client: MongoClient, settings: Settings) -> MongoDBSaver:
    return MongoDBSaver(
        client,
        db_name=settings.mongodb_db,
        checkpoint_collection_name=db.CHECKPOINTS,
        writes_collection_name=db.CHECKPOINT_WRITES,
        ttl=settings.short_term_ttl_days * SECONDS_PER_DAY,
    )


def thread_id(customer_id: str, session_id: str) -> str:
    return f"{customer_id}:{session_id}"
