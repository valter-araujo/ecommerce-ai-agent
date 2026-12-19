"""Create regular and search indexes, then wait until search indexes are queryable.

Idempotent: create_index is a no-op when the same index exists; a search index
with a different definition is updated in place.
Run: python -m scripts.create_indexes   (as seed_admin)
"""

import time

from langgraph.store.mongodb import MongoDBStore
from pymongo.operations import SearchIndexModel

from copilot import db
from copilot.config import get_settings
from copilot.indexes import REGULAR_INDEXES, memory_indexes, search_indexes, store_search_indexes, trace_indexes
from copilot.memory.checkpointer import build_checkpointer
from copilot.memory.semantic import memory_search_indexes

WAIT_SECONDS = 300
POLL_SECONDS = 5


def create_regular(database, indexes) -> None:
    for collection, keys, options, purpose in indexes:
        name = database[collection].create_index(keys, **options)
        print(f"index  {collection}.{name:<40} {purpose}")


def definition_includes(current, wanted) -> bool:
    """True when every key we asked for has the same value on the server.

    Atlas adds defaults (for example indexOptions), so equality is too strict.
    """
    if isinstance(wanted, dict):
        return isinstance(current, dict) and all(
            definition_includes(current.get(key), value) for key, value in wanted.items()
        )
    return current == wanted


def create_search(collection, wanted: list[dict]) -> None:
    existing = {index["name"]: index for index in collection.list_search_indexes()}
    for spec in wanted:
        current = existing.get(spec["name"])
        if current is None:
            collection.create_search_index(SearchIndexModel(**spec))
            print(f"search {spec['name']}: created")
        elif not definition_includes(current.get("latestDefinition", {}), spec["definition"]):
            collection.update_search_index(spec["name"], spec["definition"])
            print(f"search {spec['name']}: definition changed, updated")
        else:
            print(f"search {spec['name']}: already up to date")


def wait_queryable(collection, names: list[str]) -> bool:
    """Atlas builds search indexes asynchronously; queries fail until queryable."""
    deadline = time.monotonic() + WAIT_SECONDS
    while time.monotonic() < deadline:
        status = {index["name"]: index for index in collection.list_search_indexes() if index["name"] in names}
        pending = [name for name in names if not status.get(name, {}).get("queryable")]
        if not pending:
            print("search indexes queryable: " + ", ".join(names))
            return True
        print("waiting for: " + ", ".join(f"{name} ({status.get(name, {}).get('status', '?')})" for name in pending))
        time.sleep(POLL_SECONDS)
    print(f"timeout after {WAIT_SECONDS}s; check Atlas UI > Search & Vector Search")
    return False


def main() -> None:
    settings = get_settings()
    client = db.connect(settings, settings.admin_user)
    database = client[settings.mongodb_db]
    create_regular(database, REGULAR_INDEXES)
    # The packages create their own key indexes on first use. Creating them here, with the
    # admin user, means the API user only re-asks for indexes that already exist
    # (see CHECKPOINT_EXTRA in copilot/access.py).
    build_checkpointer(client, settings)  # unique (thread_id, checkpoint_ns, checkpoint_id) + TTL
    MongoDBStore(collection=database[db.MEMORIES])  # unique (namespace_str, key)
    print("index  checkpointer and store key indexes ensured")
    create_regular(database, memory_indexes(settings.short_term_ttl_days, settings.long_term_ttl_days))
    create_regular(database, trace_indexes(settings.trace_ttl_days))
    searched = [
        (database[db.KNOWLEDGE], search_indexes(settings.embedding_dimensions)),
        (database[db.PRODUCTS], store_search_indexes(settings.embedding_dimensions)),
        (database[db.MEMORIES], memory_search_indexes(settings.memory_embedding_dimensions)),
    ]
    for collection, wanted in searched:
        create_search(collection, wanted)
    for collection, wanted in searched:
        if not wait_queryable(collection, [spec["name"] for spec in wanted]):
            raise SystemExit(1)


if __name__ == "__main__":
    main()
