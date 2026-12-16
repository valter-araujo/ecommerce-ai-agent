"""Pre-flight check for rehearsals and demo day. Read-only: it writes nothing.

Checks the secrets, the three Atlas users and their rights, seeded data, indexes,
one vector query, $rankFusion/$scoreFusion support and the LLM provider.
Never prints secrets. Exit code 1 if any check FAILs.
Run: python -m scripts.check_env
"""

import re
import sys

from bson import json_util
from openai import OpenAI

from copilot import access, db
from copilot.config import DATA_DIR, REPO_ROOT, SECRET_NAMES, get_settings, secrets_dir
from scripts.manage_secrets import parse_env_line, secret_status
from copilot.indexes import KNOWLEDGE_TEXT_INDEX, KNOWLEDGE_VECTOR_INDEX, REGULAR_INDEXES, memory_indexes, search_indexes

WRITE_ACTIONS = {"insert", "update", "remove", "dropCollection", "createIndex", "dropIndex"}
RETAIL_COLLECTIONS = [db.CUSTOMERS, db.PRODUCTS, db.INVENTORY, db.ORDERS, db.SHIPMENTS]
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
    loose = {name: state for name, state in secret_status(secrets_dir()).items() if state.startswith("too open")}
    report("FAIL" if loose else "PASS", "secret file permissions",
           "; ".join(f"{n} {s}" for n, s in loose.items()) if loose else "owner only")
    in_env = secrets_left_in_env(REPO_ROOT / ".env")
    report("WARN" if in_env else "PASS", "no secrets in .env",
           "move them: make secrets-migrate (" + ", ".join(in_env) + ")" if in_env else "none")


def secrets_left_in_env(env_file) -> list[str]:
    if not env_file.is_file():
        return []
    lines = env_file.read_text(encoding="utf-8").splitlines()
    return [name for name, value in map(parse_env_line, lines) if name in SECRET_NAMES and value]


def rights(client, database: str, collections: list[str]) -> dict[str, set[str]]:
    """Actions the authenticated user holds on each collection (from connectionStatus)."""
    status = client.admin.command("connectionStatus", showPrivileges=True)
    found: dict[str, set[str]] = {c: set() for c in collections}
    for priv in status["authInfo"].get("authenticatedUserPrivileges", []):
        res = priv.get("resource", {})
        if res.get("anyResource") or res.get("db") in ("", database):
            whole_db = res.get("anyResource") or res.get("collection", "") == ""
            for coll in collections if whole_db else [res.get("collection")]:
                if coll in found:
                    found[coll].update(priv.get("actions", []))
    return found


def check_user(settings, uri, role: str, access: dict | None) -> None:
    client = db.connect(uri, role)
    version = client.admin.command("buildInfo")["version"]
    report("PASS", f"Atlas connection ({role})", f"MongoDB {version}")
    if access is None:
        return
    if not client.admin.command("connectionStatus")["authInfo"]["authenticatedUsers"]:
        report("WARN", f"least privilege ({role})", "no authentication (local server?); rights not checked")
        return
    held = rights(client, settings.mongodb_db, list(access["needs"]) + access["must_not_write"])
    missing = {c: sorted(a - held[c]) for c, a in access["needs"].items() if a - held[c]}
    report("FAIL" if missing else "PASS", f"required rights ({role})",
           "missing: " + "; ".join(f"{c} {a}" for c, a in missing.items()) if missing else "all present")
    extra = {c: sorted(WRITE_ACTIONS & held[c]) for c in access["must_not_write"] if WRITE_ACTIONS & held[c]}
    report("FAIL" if extra else "PASS", f"least privilege ({role})",
           "can write: " + "; ".join(f"{c} {a}" for c, a in extra.items()) if extra else
           f"no write on {len(access['must_not_write'])} protected collections")


def check_data(database) -> None:
    for name in RETAIL_COLLECTIONS:
        expected = len(json_util.loads((DATA_DIR / "seed" / f"{name}.json").read_text()))
        actual = database[name].count_documents({})
        report("PASS" if actual == expected else "FAIL", f"data {name}", f"{actual} of {expected} documents")
    with_vectors = database[db.KNOWLEDGE].count_documents({"embedding": {"$exists": True}})
    report("PASS" if with_vectors else "FAIL", f"data {db.KNOWLEDGE}", f"{with_vectors} chunks with embedding")


def check_indexes(database, settings) -> None:
    missing = []
    wanted_regular = REGULAR_INDEXES + memory_indexes(settings.short_term_ttl_days, settings.long_term_ttl_days)
    for collection, keys, _, _ in wanted_regular:
        existing = [list(ix["key"].items()) for ix in database[collection].list_indexes()]
        if [(k, v) for k, v in keys] not in existing:
            missing.append(f"{collection}{keys}")
    report("FAIL" if missing else "PASS", "regular indexes", "missing: " + "; ".join(missing) if missing else f"{len(wanted_regular)} present")
    wanted = [spec["name"] for spec in search_indexes(settings.embedding_dimensions)]
    status = {ix["name"]: ix for ix in database[db.KNOWLEDGE].list_search_indexes()}
    for name in wanted:
        ix = status.get(name)
        ok = bool(ix and ix.get("queryable"))
        report("PASS" if ok else "FAIL", f"search index {name}", ix.get("status", "?") if ix else "not created")


def check_vector_query(settings) -> None:
    """Query with a stored vector: the same chunk must come back first (no provider call)."""
    knowledge = db.connect(settings.mongodb_uri, "app")[settings.mongodb_db][db.KNOWLEDGE]
    probe = knowledge.find_one({"embedding": {"$exists": True}}, {"embedding": 1, "region": 1})
    if probe is None:
        report("FAIL", "$vectorSearch query", "no chunk to probe; run make seed")
        return
    hits = list(knowledge.aggregate([
        {"$vectorSearch": {"index": KNOWLEDGE_VECTOR_INDEX, "path": "embedding", "queryVector": probe["embedding"],
                           "numCandidates": 50, "limit": 3, "filter": {"tenantId": settings.tenant_id}}},
        {"$project": {"score": {"$meta": "vectorSearchScore"}}},
    ]))
    ok = bool(hits) and hits[0]["_id"] == probe["_id"]
    report("PASS" if ok else "FAIL", "$vectorSearch query", f"top hit {hits[0]['_id']} score {hits[0]['score']:.3f}" if hits else "no hits")


def check_fusion(database) -> None:
    """Checklist item 11: does this cluster run $rankFusion and $scoreFusion?"""
    text = {"$search": {"index": KNOWLEDGE_TEXT_INDEX, "text": {"query": "return window", "path": "text"}}}
    probes = {
        "$rankFusion": {"$rankFusion": {"input": {"pipelines": {
            "byText": [text, {"$limit": 5}], "byId": [{"$match": {}}, {"$sort": {"_id": 1}}, {"$limit": 5}]}}}},
        "$scoreFusion": {"$scoreFusion": {"input": {"pipelines": {"byText": [text, {"$limit": 5}]},
                                                    "normalization": "sigmoid"}}},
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
        run(f"model {model}", lambda m=model: (client.models.retrieve(m), report("PASS", f"model {m}", "available"))[1])
    run("embedding dimensions", lambda: check_dimensions(settings, client))


def check_dimensions(settings, client) -> None:
    vector = client.embeddings.create(model=settings.embedding_model, input="ping",
                                      dimensions=settings.embedding_dimensions).data[0].embedding
    ok = len(vector) == settings.embedding_dimensions
    report("PASS" if ok else "FAIL", "embedding dimensions", f"{len(vector)} (index expects {settings.embedding_dimensions})")


def main() -> int:
    settings = get_settings()
    check_secrets(settings)
    run("Atlas connection (admin)", lambda: check_user(settings, settings.mongodb_uri_admin, "admin", None))
    run("Atlas connection (app)", lambda: check_user(settings, settings.mongodb_uri, "app", access.COPILOT_APP))
    run("Atlas connection (retail_ro)", lambda: check_user(
        settings, settings.mongodb_uri_retail_ro, "retail_ro", access.RETAIL_RO))
    admin_db = None
    try:
        admin_db = db.connect(settings.mongodb_uri_admin, "admin")[settings.mongodb_db]
    except Exception as exc:
        report("SKIP", "data and indexes", redact(exc))
    if admin_db is not None:
        run("data", lambda: check_data(admin_db))
        run("indexes", lambda: check_indexes(admin_db, settings))
        run("$vectorSearch query", lambda: check_vector_query(settings))
        run("fusion stages", lambda: check_fusion(admin_db))
    run("LLM provider", lambda: check_llm(settings))
    failed = sum(1 for status, _, _ in results if status == "FAIL")
    print(f"\n{len(results)} checks: {failed} FAIL, {sum(1 for s, _, _ in results if s == 'WARN')} WARN")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
