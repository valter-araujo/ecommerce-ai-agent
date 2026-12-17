"""The committed synthetic dataset (data/seed/*.json) and the idempotent upsert that loads it.

Shared by the seed script and the projector's Reset demo button (copilot/demo_reset.py),
so it lives in the package the API image ships.
"""

from bson import json_util
from pymongo import ReplaceOne

from copilot.config import DATA_DIR

SEED_DIR = DATA_DIR / "seed"


def load_seed_documents(collection: str) -> list[dict]:
    """The committed synthetic documents of one retail collection."""
    return json_util.loads((SEED_DIR / f"{collection}.json").read_text())


def key_filter(doc: dict) -> dict:
    """_id plus region when the document has one.

    On a sharded cluster an upsert must name the full shard key; region is the
    candidate shard key prefix for the global collections, so seeding works on
    a replica set and on a sharded cluster alike.
    """
    return {"_id": doc["_id"], "region": doc["region"]} if "region" in doc else {"_id": doc["_id"]}


def upsert_all(collection, docs: list[dict]) -> tuple[int, int, int]:
    """Returns (inserted, changed, unchanged)."""
    result = collection.bulk_write([ReplaceOne(key_filter(d), d, upsert=True) for d in docs], ordered=False)
    inserted = result.upserted_count
    return inserted, result.modified_count, len(docs) - inserted - result.modified_count
