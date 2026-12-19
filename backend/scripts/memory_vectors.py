"""Long-term memory with Voyage vectors on the cluster (make memory-status | memory-reembed | memory-synthetic).

status     counts facts with and without a vector, and runs one semantic recall as an example
reembed    gives a vector to every fact saved before semantic recall was on (same value, updated_at refreshed)
synthetic  plans synthetic preferences for the demo customers; with --write saves them

Synthetic facts take the agent's own path: a sentence in the customer's words goes through
memory/policy.decide (allowed types and values, no PII, confidence, "said by the user") and is saved by
LongTermMemory.remember, audited in memory_audit. Their thread is SYNTHETIC_THREAD, so they can be told
apart and removed. Facts a customer already has are never overwritten. TTL: 180 days like any fact.
Run as seed_admin (python -m scripts.memory_vectors <command>); needs secrets/voyage_api_key.
"""

import random
import sys

from copilot import db
from copilot.config import get_settings
from copilot.memory import policy
from copilot.memory.long_term import FACTS_LIMIT, LongTermMemory, MemoryOwner, Origin
from copilot.memory.semantic import EMBEDDING_FIELD, memory_embeddings

SYNTHETIC_THREAD = "synthetic:memory-seed"
FACTS_PER_CUSTOMER = 2
# What a customer would say for each fact type: the policy only accepts a value the user said.
SAID = {
    "contact_channel": "Please always contact me by {value}.",
    "preferred_language": "I prefer to talk in {value}.",
    "clothing_size": "My size is {value}.",
    "shoe_size": "I always wear shoe size {value}.",
    "delivery_preference": "I always prefer {value} delivery.",
}
CONFIDENCE = 0.9
# Customers the rehearsed scenes use (smoke, scene, replay, the projector's Ana): their facts stay as the
# script expects, so "my size is M" is still saved live in front of the audience.
SCRIPTED_CUSTOMERS = {"CUS-0001", "CUS-0002", "CUS-0003", "CUS-0004", "CUS-0020"}
EXAMPLE_QUESTION = "Which coat size should I order?"


def memory_as_admin(settings):
    embeddings = memory_embeddings(settings)
    if embeddings is None:
        raise SystemExit("no secrets/voyage_api_key (or LLM_MODE=replay): semantic recall is off")
    client = db.connect(settings, settings.admin_user)
    database = client[settings.mongodb_db]
    memory = LongTermMemory(database, embeddings, settings.memory_embedding_dimensions)
    if memory.semantic is None:
        raise SystemExit(f"semantic store unavailable ({memory.semantic_status}); run make indexes first")
    return database, memory


def status(database, memory) -> None:
    facts = database[db.MEMORIES]
    total = facts.count_documents({})
    embedded = facts.count_documents({EMBEDDING_FIELD: {"$exists": True}})
    synthetic = facts.count_documents({"value.source_thread": SYNTHETIC_THREAD})
    print(f"facts {total}, with vector {embedded}, without {total - embedded}, synthetic {synthetic}")
    example = facts.find_one({EMBEDDING_FIELD: {"$exists": True}}, {"namespace": 1})
    if example is None:
        return
    owner_namespace = tuple(example["namespace"])
    items = memory.semantic.search(owner_namespace, query=EXAMPLE_QUESTION, limit=FACTS_LIMIT)
    print(f"example: {'/'.join(owner_namespace)} asked {EXAMPLE_QUESTION!r}")
    for item in items:
        print(f"  {item.score:.3f}  {item.key} = {item.value['value']}")


def reembed(database, memory) -> None:
    missing = list(
        database[db.MEMORIES].find({EMBEDDING_FIELD: {"$exists": False}}, {"namespace": 1, "key": 1, "value": 1})
    )
    for document in missing:
        fact = {"value": document["value"]["value"], "source_thread": document["value"].get("source_thread", "")}
        memory.save(tuple(document["namespace"]), document["key"], fact)
    print(f"re-embedded {len(missing)} facts")


def planned_facts(customer_id: str) -> list[tuple[str, str]]:
    """The same customer always gets the same synthetic preferences (seeded by its id)."""
    chooser = random.Random(customer_id)
    types = chooser.sample(sorted(policy.ALLOWED), FACTS_PER_CUSTOMER)
    return [(fact_type, chooser.choice(sorted(policy.ALLOWED[fact_type]))) for fact_type in types]


def synthetic(database, memory, settings, write: bool) -> None:
    query = {"tenantId": settings.tenant_id, "_id": {"$nin": sorted(SCRIPTED_CUSTOMERS)}}
    customers = database[db.CUSTOMERS].find(query, {"_id": 1, "tenantId": 1})
    counts = {"planned": 0, "kept_existing": 0, "rejected": 0, "saved": 0}
    for customer in customers:
        owner = MemoryOwner.of(customer)
        existing = memory.load(owner)
        for fact_type, value in planned_facts(customer["_id"]):
            if fact_type in existing:
                counts["kept_existing"] += 1
                continue
            decision = policy.decide(fact_type, value, CONFIDENCE, SAID[fact_type].format(value=value))
            if not decision.accepted:
                counts["rejected"] += 1
                continue
            counts["planned"] += 1
            if write:
                memory.remember(owner, decision.type, decision.value, Origin(SYNTHETIC_THREAD))
                counts["saved"] += 1
    print(", ".join(f"{name} {count}" for name, count in counts.items()))


def main(argv: list[str]) -> None:
    command = argv[0] if argv else "status"
    settings = get_settings()
    database, memory = memory_as_admin(settings)
    if command == "status":
        status(database, memory)
    elif command == "reembed":
        reembed(database, memory)
    elif command == "synthetic":
        synthetic(database, memory, settings, write="--write" in argv)
    else:
        raise SystemExit(f"unknown command {command!r}: status | reembed | synthetic [--write]")


if __name__ == "__main__":
    main(sys.argv[1:])
