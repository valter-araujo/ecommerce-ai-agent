"""Load the synthetic dataset and the knowledge base into Atlas. Idempotent.

Every document has a deterministic _id and is written with replace+upsert, so
running it twice the same day leaves the same data. Every date is moved by whole days so
the history ends on the day of the load (days_to_today): no order is in the future.
After a change to the generator, a seeded
document that the new data no longer has (an order that is not shipped yet any more,
for instance) is removed, so make check counts match. What the audience bought live
(source="live-demo") is never removed here; make stock-reset does that.
Run: python -m scripts.seed   (as seed_admin)
"""

from collections import defaultdict
from datetime import UTC, datetime, timedelta

from copilot import db
from copilot.checkout import LIVE_DEMO, SYNTHETIC
from copilot.config import get_settings
from copilot.embeddings import EmbeddingCache, cache_key, embed_texts
from copilot.knowledge import embedding_input, load_chunks
from copilot.seed_data import (  # noqa: F401 (key_filter and upsert_all re-exported for scripts and tests)
    SEED_ANCHOR,
    days_to_today,
    key_filter,
    load_seed_documents,
    shifted_document,
    upsert_all,
)
from copilot.store import product_embedding_input
from scripts.channel_daily import build_channel_daily
from scripts.synthetic_checkout import synthetic_checkout_events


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


def attach_embeddings(settings, docs: list[dict], text_of=embedding_input) -> tuple[int, int]:
    """Fill doc['embedding'] from the cache; call the provider only for misses. Returns (from cache, computed)."""
    cache = EmbeddingCache(settings.embeddings_cache_path)
    texts = [text_of(doc) for doc in docs]
    keys = [cache_key(settings.embedding_model, settings.embedding_dimensions, text) for text in texts]
    missing = [i for i, k in enumerate(keys) if cache.get(k) is None]
    if missing:
        vectors = embed_texts(settings, [texts[i] for i in missing])
        for i, vector in zip(missing, vectors):
            cache.put(keys[i], vector)
        cache.save()
    for doc, key in zip(docs, keys):
        doc["embedding"] = cache.get(key)
        doc["embeddingModel"] = settings.embedding_model
    return len(docs) - len(missing), len(missing)


def dated_seed_documents(collection: str, delta: timedelta) -> list[dict]:
    """The committed documents of one collection, every date moved by delta."""
    return [shifted_document(doc, delta) for doc in load_seed_documents(collection)]


def seeded_checkout_events(delta: timedelta = timedelta(0)) -> list[dict]:
    """The synthetic shopper funnel behind the seeded orders (source="synthetic")."""
    return synthetic_checkout_events(
        *(dated_seed_documents(name, delta) for name in (db.CUSTOMERS, db.PRODUCTS, db.INVENTORY, db.ORDERS))
    )


def report(name: str, counts: tuple[int, ...]) -> None:
    inserted, changed, same, *removed = counts
    print(f"{name:<20} {inserted:>8} {changed:>8} {same:>6} {removed[0] if removed else 0:>8}")


def main() -> None:
    settings = get_settings()
    database = db.connect(settings, settings.admin_user)[settings.mongodb_db]
    delta = days_to_today(datetime.now(UTC))
    print(f"dates moved by {delta.days} days: the history ends {SEED_ANCHOR + delta:%Y-%m-%d %H:%M} UTC")
    print(f"{'collection':<20} {'inserted':>8} {'changed':>8} {'same':>6} {'removed':>8}")
    computed = 0
    for name in db.RETAIL_COLLECTIONS:
        docs = dated_seed_documents(name, delta)
        if name == db.PRODUCTS:  # the store's semantic search ($vectorSearch on products)
            computed += attach_embeddings(settings, docs, product_embedding_input)[1]
        report(name, load_collection(database[name], docs, {"source": {"$ne": LIVE_DEMO}}))
    events = seeded_checkout_events(delta)
    report(db.CHECKOUT_EVENTS, load_collection(database[db.CHECKOUT_EVENTS], events, {"source": SYNTHETIC}))
    daily = build_channel_daily(
        events,
        dated_seed_documents(db.ORDERS, delta),
        dated_seed_documents(db.MARKETING_SPEND, delta),
        settings.tenant_id,
    )
    report(db.CHANNEL_DAILY, load_collection(database[db.CHANNEL_DAILY], daily, {"source": SYNTHETIC}))
    chunks = load_chunks(settings.tenant_id)
    from_cache, computed_chunks = attach_embeddings(settings, chunks)
    computed += computed_chunks
    report(db.KNOWLEDGE, upsert_all(database[db.KNOWLEDGE], chunks))
    print(f"embeddings: {from_cache} chunks from cache, {computed} computed by {settings.embedding_model}")
    if computed:
        print(f"cache updated: {settings.embeddings_cache_path.name} (commit it so the next seed needs no provider)")


if __name__ == "__main__":
    main()
