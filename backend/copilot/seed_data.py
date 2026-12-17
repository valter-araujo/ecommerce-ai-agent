"""The committed synthetic dataset (data/seed/*.json) and the idempotent upsert that loads it.

Shared by the seed script and the projector's Reset demo button (copilot/demo_reset.py),
so it lives in the package the API image ships.
"""

import re
from datetime import datetime, timedelta, timezone

from bson import json_util
from pymongo import ReplaceOne

from copilot.config import DATA_DIR

SEED_DIR = DATA_DIR / "seed"
SEED_ANCHOR = datetime(2026, 12, 22, 12, 0, tzinfo=timezone.utc)  # "today" in the committed files
DAY = timedelta(days=1)


def days_to_today(now: datetime) -> timedelta:
    """Whole days that move SEED_ANCHOR to the latest moment of the same clock time not after now.

    make seed moves every date by this much, so the history ends on the day it is loaded,
    with no order in the future, whatever day the demo is rehearsed or shown.
    """
    return ((now - SEED_ANCHOR) // DAY) * DAY


def shifted(value, delta: timedelta):
    """value with every datetime inside it (dicts and lists, any depth) moved by delta."""
    if isinstance(value, datetime):
        return value + delta
    if isinstance(value, dict):
        return {key: shifted(item, delta) for key, item in value.items()}
    if isinstance(value, list):
        return [shifted(item, delta) for item in value]
    return value


DATED_ID = re.compile(r"\d{4}-\d{2}-\d{2}")


def shifted_document(doc: dict, delta: timedelta) -> dict:
    """shifted(doc), and the day in an _id such as MKT-2026-12-21-EU-email moved along with it."""
    moved = shifted(doc, delta)
    if isinstance(doc["_id"], str):
        moved["_id"] = DATED_ID.sub(lambda day: f"{datetime.fromisoformat(day[0]) + delta:%Y-%m-%d}", doc["_id"])
    return moved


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
