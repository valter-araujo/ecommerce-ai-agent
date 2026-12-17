"""Load the synthetic dataset and the knowledge base into Atlas. Idempotent.

Every document has a deterministic _id and is written with replace+upsert, so
running it twice leaves the same data. After a change to the generator, a seeded
document that the new data no longer has (an order that is not shipped yet any more,
for instance) is removed, so make check counts match. What the audience bought live
(source="live-demo") is never removed here; make stock-reset does that.
Run: python -m scripts.seed   (as seed_admin)
"""

from collections import defaultdict

from bson import json_util
from pymongo import ReplaceOne

from copilot import db
from copilot.checkout import LIVE_DEMO, SYNTHETIC
from copilot.config import DATA_DIR, get_settings
from copilot.embeddings import EmbeddingCache, cache_key, embed_texts
from copilot.knowledge import embedding_input, load_chunks
from scripts.channel_daily import build_channel_daily
from scripts.synthetic_checkout import synthetic_checkout_events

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


def remove_stale(collection, docs: list[dict], seeded_only: dict) -> int:
    """Delete the documents matching seeded_only that the seed no longer has under the same key; returns how many.

    The key is _id plus region (see key_filter): a document whose region changed (an order event of a
    customer who moved to another region in the generator) is removed here and inserted again by the
    upsert. Without this, the upsert would look for {_id, new region}, find nothing and hit the old _id.
    """
    ids_by_region = defaultdict(list)
    for doc in docs:
        ids_by_region[doc.get("region")].append(doc["_id"])
    same_key = [{"region": region, "_id": {"$in": ids}} for region, ids in ids_by_region.items()]
    return collection.delete_many({**seeded_only, "$nor": same_key}).deleted_count


def load_collection(collection, docs: list[dict], seeded_only: dict) -> tuple[int, int, int, int]:
    """Remove the stale documents, then upsert the seed: (inserted, changed, unchanged, removed)."""
    removed = remove_stale(collection, docs, seeded_only)
    return *upsert_all(collection, docs), removed


def attach_embeddings(settings, chunks: list[dict]) -> tuple[int, int]:
    """Fill chunk['embedding'] from the cache; call the provider only for misses."""
    cache = EmbeddingCache(settings.embeddings_cache_path)
    keys = [cache_key(settings.embedding_model, settings.embedding_dimensions, embedding_input(c)) for c in chunks]
    missing = [i for i, k in enumerate(keys) if cache.get(k) is None]
    if missing:
        vectors = embed_texts(settings, [embedding_input(chunks[i]) for i in missing])
        for i, vector in zip(missing, vectors):
            cache.put(keys[i], vector)
        cache.save()
    for chunk, key in zip(chunks, keys):
        chunk["embedding"] = cache.get(key)
        chunk["embeddingModel"] = settings.embedding_model
    return len(chunks) - len(missing), len(missing)


def seeded_checkout_events() -> list[dict]:
    """The synthetic shopper funnel behind the seeded orders (source="synthetic")."""
    return synthetic_checkout_events(
        *(load_seed_documents(name) for name in (db.CUSTOMERS, db.PRODUCTS, db.INVENTORY, db.ORDERS))
    )


def report(name: str, counts: tuple[int, ...]) -> None:
    inserted, changed, same, *removed = counts
    print(f"{name:<20} {inserted:>8} {changed:>8} {same:>6} {removed[0] if removed else 0:>8}")


def main() -> None:
    settings = get_settings()
    database = db.connect(settings, settings.admin_user)[settings.mongodb_db]
    print(f"{'collection':<20} {'inserted':>8} {'changed':>8} {'same':>6} {'removed':>8}")
    for name in db.RETAIL_COLLECTIONS:
        report(name, load_collection(database[name], load_seed_documents(name), {"source": {"$ne": LIVE_DEMO}}))
    events = seeded_checkout_events()
    report(db.CHECKOUT_EVENTS, load_collection(database[db.CHECKOUT_EVENTS], events, {"source": SYNTHETIC}))
    daily = build_channel_daily(
        events, load_seed_documents(db.ORDERS), load_seed_documents(db.MARKETING_SPEND), settings.tenant_id
    )
    report(db.CHANNEL_DAILY, load_collection(database[db.CHANNEL_DAILY], daily, {"source": SYNTHETIC}))
    chunks = load_chunks(settings.tenant_id)
    from_cache, computed = attach_embeddings(settings, chunks)
    report(db.KNOWLEDGE, upsert_all(database[db.KNOWLEDGE], chunks))
    print(f"embeddings: {from_cache} from cache, {computed} computed by {settings.embedding_model}")
    if computed:
        print(f"cache updated: {settings.embeddings_cache_path.name} (commit it so the next seed needs no provider)")


if __name__ == "__main__":
    main()
