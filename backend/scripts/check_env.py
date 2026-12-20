"""Pre-flight check for rehearsals and demo day. Read-only: it writes nothing.

Checks the secrets, the three Atlas users and their rights, seeded data, indexes,
one vector query, the execution plans of the order tool, $rankFusion/$scoreFusion support and the LLM provider.
Never prints secrets. Exit code 1 if any check FAILs.
Run: python -m scripts.check_env
"""

import re
import sys
from collections import Counter

from openai import OpenAI
from pymongo.errors import OperationFailure

from copilot import access, db
from copilot.checkout import LIVE_DEMO
from copilot.config import SECRET_NAMES, DbUser, get_settings
from copilot.indexes import (
    KNOWLEDGE_TEXT_INDEX,
    REGULAR_INDEXES,
    memory_indexes,
    search_indexes,
    store_search_indexes,
    trace_indexes,
)
from copilot.memory.semantic import (
    EMBEDDING_FIELD,
    MEMORY_VECTOR_INDEX,
    NAMESPACE_FILTER,
    memory_embeddings,
    memory_search_indexes,
)
from copilot.replay import LLMMode, Recording, Section
from copilot.tools.semantic_search import KnowledgeQuery, Rerank, search_knowledge, search_knowledge_reranked
from scripts.explain_queries import agent_reads_without_index, demo_customer, explain_all, order_tool_reads
from scripts.manage_secrets import legacy_secrets_left, secret_status
from scripts.seed import load_seed_documents

AUTHENTICATION_FAILED = 18  # MongoDB error code for a wrong user name or password
WRITE_ACTIONS = {"insert", "update", "remove", "dropCollection", "createIndex", "dropIndex"}
results: list[tuple[str, str, str]] = []


def report(status: str, check: str, detail: str = "") -> None:
    results.append((status, check, detail))
    print(f"[{status:<4}] {check:<38} {detail}")


def redact(text: str) -> str:
    """Hide credentials if a driver error ever echoes a connection string."""
    return re.sub(r"(mongodb(\+srv)?://)[^@\s]+@", r"\1***@", str(text))[:160]


def run(check: str, fn) -> None:
    try:
        fn()
    except Exception as exc:  # each check is isolated: one failure does not hide the others
        report("FAIL", check, redact(f"{type(exc).__name__}: {exc}"))


def check_secrets(settings) -> None:
    missing = [name for name in SECRET_NAMES if getattr(settings, name) is None]
    report("FAIL" if missing else "PASS", "secrets set", "missing: " + ", ".join(missing) if missing else "all set")
    loose = {name: state for name, state in secret_status().items() if state.startswith("too open")}
    report(
        "FAIL" if loose else "PASS",
        "secret file permissions",
        "; ".join(f"{name} {state}" for name, state in loose.items()) if loose else "owner only",
    )
    leftovers = legacy_secrets_left()
    report(
        "WARN" if leftovers else "PASS",
        "no secrets outside secrets/",
        "move them: make secrets-migrate (" + ", ".join(leftovers) + ")" if leftovers else "none",
    )
    host_has_credentials = "@" in (settings.mongodb_host or "")
    report(
        "FAIL" if host_has_credentials else "PASS",
        "MONGODB_HOST without credentials",
        "remove user and password from MONGODB_HOST" if host_has_credentials else settings.mongodb_host or "not set",
    )


def rights(client, database: str, collections: list[str]) -> dict[str, set[str]]:
    """Actions the authenticated user holds on each collection (from connectionStatus)."""
    status = client.admin.command("connectionStatus", showPrivileges=True)
    held: dict[str, set[str]] = {collection: set() for collection in collections}
    for privilege in status["authInfo"].get("authenticatedUserPrivileges", []):
        for collection in collections_covered(privilege.get("resource", {}), database, collections):
            held[collection].update(privilege.get("actions", []))
    return held


def collections_covered(resource: dict, database: str, collections: list[str]) -> list[str]:
    """Which of our collections one privilege resource applies to."""
    if resource.get("anyResource"):
        return collections
    if resource.get("db") not in ("", database):
        return []
    named = resource.get("collection", "")
    return collections if named == "" else [named] if named in collections else []


def check_user(settings, user: DbUser, access: dict | None) -> None:
    """Connect as one database user; for the API users, compare their rights with copilot/access.py."""
    role = user.label
    with db.connect(settings, user) as client:  # closed here: each open client keeps its own connections
        if not check_connection(client, user) or access is None:
            return
        if not authenticated_as(client):
            report("WARN", f"least privilege ({role})", "no authentication (local server?); rights not checked")
            return
        held = rights(client, settings.mongodb_db, list(access["needs"]) + access["must_not_write"])
    check_required_rights(role, held, access["needs"])
    check_least_privilege(role, held, access["must_not_write"])


def check_connection(client, user: DbUser) -> bool:
    check = f"Atlas connection ({user.label})"
    try:
        version = client.admin.command("buildInfo")["version"]
    except OperationFailure as error:
        if error.code != AUTHENTICATION_FAILED:
            raise
        report(
            "FAIL",
            check,
            f"Atlas refused user {user.username}: user name or password does not match. "
            f"Copy the password again and run: make secret NAME={user.secret_name}",
        )
        return False
    report("PASS", check, f"MongoDB {version}" + describe_login(authenticated_as(client)))
    return True


def authenticated_as(client) -> dict:
    """Who the server says this client is, so a wrong user or an extra role shows in the report."""
    info = client.admin.command("connectionStatus")["authInfo"]
    if not info["authenticatedUsers"]:
        return {}
    return {
        "user": info["authenticatedUsers"][0]["user"],
        "roles": sorted(f"{role['role']}@{role['db']}" for role in info["authenticatedUserRoles"]),
    }


def describe_login(login: dict) -> str:
    return f" as {login['user']}, roles: {', '.join(login['roles'])}" if login else ""


def check_required_rights(role: str, held: dict[str, set[str]], needs: dict[str, set[str]]) -> None:
    missing = {
        collection: sorted(actions - held[collection])
        for collection, actions in needs.items()
        if actions - held[collection]
    }
    detail = "missing: " + "; ".join(f"{c} {a}" for c, a in missing.items()) if missing else "all present"
    report("FAIL" if missing else "PASS", f"required rights ({role})", detail)


def check_least_privilege(role: str, held: dict[str, set[str]], protected: list[str]) -> None:
    writes = {
        collection: sorted(WRITE_ACTIONS & held[collection])
        for collection in protected
        if WRITE_ACTIONS & held[collection]
    }
    detail = (
        "can write: " + "; ".join(f"{c} {a}" for c, a in writes.items())
        if writes
        else f"no write on {len(protected)} protected collections"
    )
    report("FAIL" if writes else "PASS", f"least privilege ({role})", detail)


# Orders bought live on the phone (DIF-10) are not part of the seed; make stock-reset removes them.
SEEDED_ONLY = {"source": {"$ne": LIVE_DEMO}}


def check_data(database) -> None:
    for name in db.RETAIL_COLLECTIONS:
        expected = len(load_seed_documents(name))
        actual = database[name].count_documents(SEEDED_ONLY)
        report("PASS" if actual == expected else "FAIL", f"data {name}", f"{actual} of {expected} documents")
    with_vectors = database[db.KNOWLEDGE].count_documents({"embedding": {"$exists": True}})
    report("PASS" if with_vectors else "FAIL", f"data {db.KNOWLEDGE}", f"{with_vectors} chunks with embedding")
    products = len(load_seed_documents(db.PRODUCTS))
    embedded = database[db.PRODUCTS].count_documents({"embedding": {"$exists": True}})
    detail = f"{embedded} of {products} with embedding"
    report("PASS" if embedded == products else "FAIL", "data products (store)", detail)


def check_indexes(database, settings) -> None:
    check_regular_indexes(
        database,
        REGULAR_INDEXES
        + memory_indexes(settings.short_term_ttl_days, settings.long_term_ttl_days)
        + trace_indexes(settings.trace_ttl_days),
    )
    check_search_indexes(database[db.KNOWLEDGE], search_indexes(settings.embedding_dimensions))
    check_search_indexes(database[db.PRODUCTS], store_search_indexes(settings.embedding_dimensions))
    if settings.voyage_api_key is None:
        report("SKIP", f"search index {MEMORY_VECTOR_INDEX}", "no voyage_api_key: semantic recall off")
    else:
        check_search_indexes(database[db.MEMORIES], memory_search_indexes(settings.memory_embedding_dimensions))


def check_regular_indexes(database, wanted: list) -> None:
    missing = []
    for collection, keys, _, _ in wanted:
        existing = [list(index["key"].items()) for index in database[collection].list_indexes()]
        if list(keys) not in existing:
            missing.append(f"{collection}{keys}")
    detail = "missing: " + "; ".join(missing) if missing else f"{len(wanted)} present"
    report("FAIL" if missing else "PASS", "regular indexes", detail)


def check_search_indexes(collection, wanted: list[dict]) -> None:
    on_server = {index["name"]: index for index in collection.list_search_indexes()}
    for spec in wanted:
        index = on_server.get(spec["name"])
        queryable = bool(index and index.get("queryable"))
        detail = index.get("status", "?") if index else "not created"
        report("PASS" if queryable else "FAIL", f"search index {spec['name']}", detail)


def check_vector_query(settings) -> None:
    """The agent's own search, as copilot_app, with a stored vector: that chunk must come back first."""
    with db.connect(settings, settings.app_user) as client:
        knowledge = client[settings.mongodb_db][db.KNOWLEDGE]
        probe = knowledge.find_one({"embedding": {"$exists": True}}, {"embedding": 1, "region": 1, "locale": 1})
        if probe is None:
            report("FAIL", "$vectorSearch query", "no chunk to probe; run make seed")
            return
        query = KnowledgeQuery(
            tenant_id=settings.tenant_id, region=probe["region"], limit=3, min_score=0, locale=probe["locale"]
        )
        hits = search_knowledge(knowledge, probe["embedding"], query).hits
    found_itself = bool(hits) and hits[0]["_id"] == probe["_id"]
    detail = f"top hit {hits[0]['_id']} score {hits[0]['score']:.3f}" if hits else "no hits"
    report("PASS" if found_itself else "FAIL", "$vectorSearch query", detail)


def check_rerank_query(settings) -> None:
    """The agent's two-stage retrieval as copilot_app: $rerank must run, or retrieval silently falls back."""
    if not settings.retrieval_rerank_model:
        report("PASS", "$rerank query", "off (RETRIEVAL_RERANK_MODEL empty)")
        return
    with db.connect(settings, settings.app_user) as client:
        knowledge = client[settings.mongodb_db][db.KNOWLEDGE]
        probe = knowledge.find_one(
            {"embedding": {"$exists": True}}, {"embedding": 1, "region": 1, "locale": 1, "text": 1}
        )
        if probe is None:
            report("FAIL", "$rerank query", "no chunk to probe; run make seed")
            return
        query = KnowledgeQuery(
            tenant_id=settings.tenant_id, region=probe["region"], limit=3, min_score=0, locale=probe["locale"]
        )
        rerank = Rerank(settings.retrieval_rerank_model, settings.retrieval_rerank_candidates, 0)
        result = search_knowledge_reranked(knowledge, probe["embedding"], probe["text"], query, rerank)
    if not result.reranked:
        hint = "turn on Project Settings > Native Reranking; retrieval uses the vector search alone"
        report("WARN", "$rerank query", f"{result.rerank_error} ({hint})")
        return
    found_itself = bool(result.hits) and result.hits[0]["_id"] == probe["_id"]
    detail = (
        f"{rerank.model}: top hit {result.hits[0]['_id']} score {result.hits[0]['score']:.3f}"
        if result.hits
        else "no hits"
    )
    report("PASS" if found_itself else "FAIL", "$rerank query", detail)


def check_order_plans(settings) -> None:
    """DIF-05: every read of the order tool, explained as retail_ro, uses an index (no COLLSCAN)."""
    with db.connect(settings, settings.retail_user) as client:
        database = client[settings.mongodb_db]
        plans = explain_all(order_tool_reads(database, demo_customer(database, settings.tenant_id)))
    missing = agent_reads_without_index(plans)
    used = sorted({plan.index for read, plan in plans if read.made_by_agent and plan.index})
    detail = "no index: " + ", ".join(missing) if missing else "indexes " + ", ".join(used)
    report("FAIL" if missing else "PASS", "order tool uses indexes", detail)


def check_fusion(database) -> None:
    """Checklist item 11: does this cluster run $rankFusion and $scoreFusion?"""
    text = {"$search": {"index": KNOWLEDGE_TEXT_INDEX, "text": {"query": "return window", "path": "text"}}}
    probes = {
        "$rankFusion": {
            "$rankFusion": {
                "input": {
                    "pipelines": {
                        "byText": [text, {"$limit": 5}],
                        "byId": [{"$match": {}}, {"$sort": {"_id": 1}}, {"$limit": 5}],
                    }
                }
            }
        },
        "$scoreFusion": {
            "$scoreFusion": {"input": {"pipelines": {"byText": [text, {"$limit": 5}]}, "normalization": "sigmoid"}}
        },
    }
    for stage, pipeline_stage in probes.items():
        try:
            count = len(list(database[db.KNOWLEDGE].aggregate([pipeline_stage, {"$limit": 3}])))
            report("PASS", f"{stage} supported", f"{count} results")
        except Exception as exc:
            report("WARN", f"{stage} supported", "no: " + redact(exc))


def check_llm(settings) -> None:
    if settings.openai_api_key is None:
        report("SKIP", "LLM provider", "OPENAI_API_KEY missing")
        return
    client = OpenAI(api_key=settings.openai_api_key.get_secret_value())
    for model in (settings.llm_model, settings.embedding_model):
        run(f"model {model}", lambda name=model: check_model(client, name))
    run("embedding dimensions", lambda: check_dimensions(settings, client))


def check_memory_embeddings(settings) -> None:
    """The Voyage key (Atlas model API key) answers and gives the vector size the memory index expects."""
    embeddings = memory_embeddings(settings)
    if embeddings is None:
        report("SKIP", "memory embeddings", "no voyage_api_key or LLM_MODE=replay: semantic recall off")
        return
    vector = embeddings.embed_query("ping")
    expected = settings.memory_embedding_dimensions
    ok = len(vector) == expected
    detail = f"{settings.memory_embedding_model}: {len(vector)} (index expects {expected})"
    report("PASS" if ok else "FAIL", "memory embeddings", detail)


def check_memory_vector_query(settings) -> None:
    """The memory's own search, as copilot_app: a stored fact's vector must find that fact first."""
    check = "memory $vectorSearch as copilot_app"
    if memory_embeddings(settings) is None:
        report("SKIP", check, "no voyage_api_key: semantic recall off")
        return
    with db.connect(settings, settings.app_user) as client:
        memories = client[settings.mongodb_db][db.MEMORIES]
        probe = memories.find_one({EMBEDDING_FIELD: {"$exists": True}}, {EMBEDDING_FIELD: 1, NAMESPACE_FILTER: 1})
        if probe is None:
            report("FAIL", check, "no fact with a vector; run make memory-reembed")
            return
        hits = list(memories.aggregate(memory_vector_probe(probe)))
    found_itself = bool(hits) and hits[0]["_id"] == probe["_id"]
    detail = f"top hit score {hits[0]['score']:.3f}" if hits else "no hits"
    report("PASS" if found_itself else "FAIL", check, detail)


def memory_vector_probe(probe: dict) -> list[dict]:
    """$vectorSearch on memory_vector with the probe's own vector, inside its namespace."""
    return [
        {
            "$vectorSearch": {
                "index": MEMORY_VECTOR_INDEX,
                "path": EMBEDDING_FIELD,
                "queryVector": probe[EMBEDDING_FIELD],
                "filter": {NAMESPACE_FILTER: own_namespace(probe[NAMESPACE_FILTER])},
                "numCandidates": 20,
                "limit": 1,
            }
        },
        {"$project": {"score": {"$meta": "vectorSearchScore"}}},
    ]


def own_namespace(prefixes: str | list[str]) -> str:
    """MongoDBStore keeps every prefix of the namespace (a list); the filter takes one: the fact's own, the longest."""
    return max(prefixes, key=len) if isinstance(prefixes, list) else prefixes


def check_replay(settings) -> None:
    """The fallback for a failed network or LLM: how much of the rehearsal is recorded."""
    recording = Recording(settings.replay_path)
    answers = recording.count(Section.ANSWER_BY_QUESTION)
    detail = f"LLM_MODE={settings.llm_mode}; {answers} questions recorded"
    if answers:
        report("PASS", "LLM replay recording", detail)
    else:
        report(
            "FAIL" if settings.llm_mode == LLMMode.REPLAY else "WARN",
            "LLM replay recording",
            detail + "; run make replay-record",
        )


def check_model(client, model: str) -> None:
    client.models.retrieve(model)  # raises if the key cannot use this model
    report("PASS", f"model {model}", "available")


def check_dimensions(settings, client) -> None:
    vector = (
        client.embeddings.create(model=settings.embedding_model, input="ping", dimensions=settings.embedding_dimensions)
        .data[0]
        .embedding
    )
    ok = len(vector) == settings.embedding_dimensions
    report(
        "PASS" if ok else "FAIL",
        "embedding dimensions",
        f"{len(vector)} (index expects {settings.embedding_dimensions})",
    )


def main() -> int:
    settings = get_settings()
    check_secrets(settings)
    run("Atlas connection (admin)", lambda: check_user(settings, settings.admin_user, None))
    run("Atlas connection (app)", lambda: check_user(settings, settings.app_user, access.COPILOT_APP))
    run("Atlas connection (retail_ro)", lambda: check_user(settings, settings.retail_user, access.RETAIL_RO))
    run("Atlas connection (checkout)", lambda: check_user(settings, settings.checkout_user, access.CHECKOUT_APP))
    run("Atlas connection (reset)", lambda: check_user(settings, settings.demo_reset_user, access.DEMO_RESET))
    run("Atlas connection (metrics_ro)", lambda: check_metrics_user(settings))
    if settings.admin_user.password is None:
        report("SKIP", "data and indexes", "no seed_admin password")
    else:
        run("data and indexes", lambda: check_cluster_contents(settings))
    run("LLM provider", lambda: check_llm(settings))
    run("memory embeddings", lambda: check_memory_embeddings(settings))
    run("memory $vectorSearch as copilot_app", lambda: check_memory_vector_query(settings))
    run("LLM replay recording", lambda: check_replay(settings))
    return print_summary()


def check_metrics_user(settings) -> None:
    """The Grafana collector's user (DIF-02): replica set state and the oplog window, what its panels read."""
    user = settings.metrics_user()
    if user.password is None:
        report("WARN", "Atlas connection (metrics_ro)", "no password: Grafana Atlas panels stay empty")
        return
    with db.connect(settings, user) as client:
        members = [member["stateStr"] for member in client.admin.command("replSetGetStatus")["members"]]
        report("PASS", "replica set status (metrics_ro)", f"{len(members)} members: {', '.join(sorted(members))}")
        try:
            hours = oplog_window_hours(client)
        except OperationFailure as error:
            report("WARN", "oplog window (metrics_ro)", f"no read on local: {error.code_name or error.code}")
            return
        report("PASS", "oplog window (metrics_ro)", f"{hours:.1f} h")


def oplog_window_hours(client) -> float:
    oplog = client.local["oplog.rs"]
    oldest = oplog.find_one({}, {"ts": 1}, sort=[("$natural", 1)])["ts"].as_datetime()
    newest = oplog.find_one({}, {"ts": 1}, sort=[("$natural", -1)])["ts"].as_datetime()
    return (newest - oldest).total_seconds() / 3600


def check_cluster_contents(settings) -> None:
    """Data, indexes and query features, read with the seed_admin user."""
    with db.connect(settings, settings.admin_user) as client:
        database = client[settings.mongodb_db]
        run("data", lambda: check_data(database))
        run("indexes", lambda: check_indexes(database, settings))
        run("$vectorSearch query", lambda: check_vector_query(settings))
        run("$rerank query", lambda: check_rerank_query(settings))
        run("fusion stages", lambda: check_fusion(database))
    run("order tool uses indexes", lambda: check_order_plans(settings))


def print_summary() -> int:
    """Exit code 1 when any check failed."""
    counts = Counter(status for status, _, _ in results)
    print(f"\n{len(results)} checks: {counts['FAIL']} FAIL, {counts['WARN']} WARN")
    return 1 if counts["FAIL"] else 0


if __name__ == "__main__":
    sys.exit(main())
