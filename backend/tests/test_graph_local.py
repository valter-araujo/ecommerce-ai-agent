"""Whole graph against a local Atlas (mongodb-atlas-local image), offline LLM.

Skipped unless LOCAL_ATLAS_URI is set, for example:
  docker run -d -p 27017:27017 mongodb/mongodb-atlas-local:8
  LOCAL_ATLAS_URI="mongodb://localhost:27017/?directConnection=true" pytest tests/test_graph_local.py
Uses its own database (retail_demo_it) and drops it first. Retrieval QUALITY is
not tested here (the offline embedder is not semantic); only the mechanics.
"""

import os
import time

import pytest
from bson import ObjectId
from langgraph.store.mongodb import MongoDBStore
from pymongo import MongoClient

from copilot import db
from copilot.agent import Agent
from copilot.config import Settings
from copilot.graph.nodes import Deps
from copilot.indexes import REGULAR_INDEXES, memory_indexes, search_indexes, trace_indexes
from copilot.knowledge import embedding_input, load_chunks
from copilot.memory.checkpointer import build_checkpointer
from copilot.memory.long_term import LongTermMemory
from copilot.my_account import account_card
from copilot.replay import Recording, RecordingLLM, ReplayLLM, recording_embedder, replay_embedder
from copilot.routes import Route
from scripts.create_indexes import create_regular, create_search, wait_queryable
from scripts.scene import QUALITY_PREFIX, chunk_regions, run_scene
from scripts.seed import load_seed_documents, upsert_all
from scripts.smoke import run_scenarios
from tests.fakes import FakeLLM, hashing_embed

URI = os.environ.get("LOCAL_ATLAS_URI")
pytestmark = pytest.mark.skipif(not URI, reason="LOCAL_ATLAS_URI not set")
DB = "retail_demo_it"


@pytest.fixture(scope="module")
def stack():
    client = MongoClient(URI, tz_aware=True)
    client.drop_database(DB)
    database = client[DB]
    for name in db.RETAIL_COLLECTIONS:
        upsert_all(database[name], load_seed_documents(name))
    chunks = load_chunks("myonlineretail")
    for chunk in chunks:
        chunk["embedding"] = hashing_embed(embedding_input(chunk))
    upsert_all(database[db.KNOWLEDGE], chunks)
    settings = Settings(mongodb_db=DB, retrieval_min_score=0.6, _env_file=None)
    create_regular(database, REGULAR_INDEXES)
    build_checkpointer(client, settings)
    MongoDBStore(collection=database[db.MEMORIES])
    create_regular(database, memory_indexes(settings.short_term_ttl_days, settings.long_term_ttl_days))
    create_regular(database, trace_indexes(settings.trace_ttl_days))
    create_search(database[db.KNOWLEDGE], search_indexes(1536))
    assert wait_queryable(database[db.KNOWLEDGE], ["knowledge_vector", "knowledge_text"])
    time.sleep(2)  # let mongot catch up with the inserted vectors
    deps = Deps(
        settings=settings,
        llm=FakeLLM(),
        embed_query=hashing_embed,
        app_db=database,
        retail_db=database,
        memory=LongTermMemory(database),
    )
    agent = Agent(deps, build_checkpointer(client, settings))
    yield agent, database
    client.close()


def test_demo_scenarios_offline(stack):
    agent, database = stack
    results = run_scenarios(agent, lambda: database[db.ORDERS].count_documents({}))
    failures = [(name, detail) for name, ok, detail in results if not ok and not name.startswith("3")]
    assert failures == []


def agent_with(stack, llm, embed_query) -> Agent:
    """The stack's agent, with another LLM and question embedder."""
    agent, database = stack
    deps = Deps(
        settings=Settings(mongodb_db=DB, retrieval_min_score=0.6, _env_file=None),
        llm=llm,
        embed_query=embed_query,
        app_db=database,
        retail_db=database,
        memory=LongTermMemory(database),
    )
    return Agent(deps, agent.graph.checkpointer)


def test_replay_plays_the_recorded_demo_without_the_provider(stack, tmp_path):
    _, database = stack
    orders_count = lambda: database[db.ORDERS].count_documents({})  # noqa: E731
    recording = Recording(tmp_path / "replay.json")
    recorder = agent_with(stack, RecordingLLM(FakeLLM(), recording), recording_embedder(hashing_embed, recording))
    recorded = run_scenarios(recorder, orders_count)

    played = Recording(tmp_path / "replay.json")
    player = agent_with(stack, ReplayLLM(played), replay_embedder(played, 1536))
    replayed = run_scenarios(player, orders_count)
    assert [(name, ok) for name, ok, _ in replayed] == [(name, ok) for name, ok, _ in recorded]
    turn = player.ask("CUS-0001", "it-replay", "Can I return a coat I bought 40 days ago in Madrid?")
    answer = next(item for item in turn["trace"] if item["node"] == "answer")
    assert answer["detail"]["model"].endswith("(replay)")


def test_retrieval_filters_by_region_and_applies_floor(stack):
    agent, _ = stack
    turn = agent.ask("CUS-0001", "it-retrieval", "Can I return a coat I bought 40 days ago in Madrid?")
    retrieval = next(item for item in turn["trace"] if item["collection"] == db.KNOWLEDGE)
    assert turn["route"] == Route.RETRIEVE
    assert retrieval["detail"]["filter"]["region"] == ["EU", "GLOBAL"]
    assert retrieval["detail"]["filter"]["locale"] == "en"
    assert all(not h["id"].startswith(("shipping-us",)) for h in retrieval["detail"]["hits"])
    assert all(h["kept"] == (h["score"] >= 0.6) for h in retrieval["detail"]["hits"])


def test_order_answer_shows_both_reads(stack):
    agent, _ = stack
    turn = agent.ask("CUS-0020", "it-orders", "Where is ORD-100006?")
    reads = [(item["node"], item["collection"]) for item in turn["trace"] if item["op"] == "read"]
    assert ("orders_lookup", db.ORDERS) in reads and ("orders_lookup", db.SHIPMENTS) in reads
    shipments = next(item for item in turn["trace"] if item["collection"] == db.SHIPMENTS)
    assert shipments["detail"]["found"] == ["ORD-100006"]
    assert shipments["ms"] >= 0


def test_portuguese_screen_retrieves_only_portuguese_chunks(stack):
    agent, _ = stack
    # English wording on purpose: the routing rules are English, and this test is about the filter.
    question = "Can I return a coat I bought 40 days ago in Madrid?"
    turn = agent.ask("CUS-0001", "it-retrieval-pt", question, locale="pt-BR")
    retrieval = next(item for item in turn["trace"] if item["collection"] == db.KNOWLEDGE)
    assert retrieval["detail"]["filter"]["locale"] == "pt-BR"
    assert retrieval["detail"]["hits"] and all(h["id"].startswith("pt-BR/") for h in retrieval["detail"]["hits"])


def test_score_floor_gives_not_found_without_llm(stack):
    agent, database = stack
    strict_settings = Settings(mongodb_db=DB, retrieval_min_score=0.999, _env_file=None)
    deps = Deps(
        settings=strict_settings,
        llm=FakeLLM(),
        embed_query=hashing_embed,
        app_db=database,
        retail_db=database,
        memory=LongTermMemory(database),
    )
    strict = Agent(deps, agent.graph.checkpointer)
    turn = strict.ask("CUS-0001", "it-floor", "What is the shipping cost to Antarctica by drone?")
    assert turn["route"] == Route.RETRIEVE and "could not find" in turn["reply"]
    assert next(item for item in turn["trace"] if item["node"] == "answer")["op"] == "decide"  # no LLM call


def test_checkpoints_and_audit_are_written(stack):
    agent, database = stack
    agent.ask("CUS-0002", "it-audit", "I prefer email, my address is someone@example.com")
    assert database[db.CHECKPOINTS].count_documents({"thread_id": "CUS-0002:it-audit"}) > 0
    assert database[db.CHECKPOINTS].find_one({"thread_id": "CUS-0002:it-audit"})["created_at"]
    audit = list(database[db.MEMORY_AUDIT].find({"namespace": "myonlineretail/CUS-0002/facts"}))
    ops = {(a["op"], a["reason"]) for a in audit}
    assert ("create", "allowed") in ops and ("reject", "pii:email") in ops
    assert all("example.com" not in str(a) for a in audit)  # PII never stored, not even in the audit


def test_portuguese_preference_is_saved_and_read_in_a_new_session(stack):
    """The projector example: tell the agent Ana's channel, then ask for it in another session."""
    agent, database = stack
    saved = agent.ask("CUS-0020", "it-pt-save", "A Ana prefere ser contatada pelo WhatsApp", locale="pt-BR")
    nodes = [item["node"] for item in saved["trace"]]
    assert nodes.index("memory_policy") < nodes.index("answer")  # the answer knows what was just saved
    proposal = next(item for item in saved["trace"] if item["node"] == "memory_policy")
    assert proposal["op"] == "llm" and proposal["detail"]["candidates"] == 1  # the model call is its own row
    assert "tokens" in proposal["detail"] and proposal["detail"]["llm_ms"] == proposal["ms"]
    assert "Saved in this turn: contact_channel=whatsapp" in saved["reply"]  # FakeLLM echoes the last context line
    facts = {"namespace": ["myonlineretail", "CUS-0020", "facts"], "key": "contact_channel"}  # not recent_topics
    stored = database[db.MEMORIES].find_one(facts)
    assert stored and stored["key"] == "contact_channel" and stored["value"]["value"] == "whatsapp"
    turn = agent.ask("CUS-0020", "it-pt-ask", "Qual o canal preferido da Ana?", locale="pt-BR")
    loaded = next(item for item in turn["trace"] if item["node"] == "load_memory" and "facts" in item["detail"])
    assert turn["route"] == Route.DIRECT and loaded["detail"]["facts"] == {"contact_channel": "whatsapp"}


def test_demo_customers_one_per_country(stack):
    from copilot.api import first_customer_per_country

    _, database = stack
    cards = first_customer_per_country(database[db.CUSTOMERS], "myonlineretail")
    assert [card["country"] for card in cards.values()] == ["BR", "MX", "ES", "US", "SG"]
    assert cards["CUS-0020"]["name"] == "Ana Souza"


def test_each_demo_customer_shops_from_a_region_with_its_own_stock(stack):
    """Mexico is served by the US warehouses: no customer outside Brazil sees the São Paulo stock."""
    from copilot.api import first_customer_per_country

    _, database = stack
    cards = first_customer_per_country(database[db.CUSTOMERS], "myonlineretail")
    regions = {card["country"]: card["region"] for card in cards.values()}
    assert regions == {"BR": "LATAM", "MX": "US", "ES": "EU", "US": "US", "SG": "APAC"}
    mexican = next(card["id"] for card in cards.values() if card["country"] == "MX")
    markets = {card["country"]: card["market"] for card in cards.values()}
    assert markets == {"BR": "LATAM", "MX": "LATAM", "ES": "EU", "US": "US", "SG": "APAC"}
    assert account_card(database, "myonlineretail", mexican)["region"] == "LATAM"


def test_mira_answers_a_mexican_customer_with_the_us_policies(stack):
    agent, database = stack
    mexican = database[db.CUSTOMERS].find_one({"country": "MX"}, sort=[("_id", 1)])["_id"]
    turn = agent.ask(mexican, "it-mexico", "How long does shipping take?", locale="es")
    scope = next(item for item in turn["trace"] if item["node"] == "resolve_scope")
    assert scope["detail"]["region"] == "US"
    retrieval = [item for item in turn["trace"] if item["collection"] == db.KNOWLEDGE]
    assert all(item["detail"]["filter"]["region"] == ["US", "GLOBAL"] for item in retrieval)


def test_europe_latin_america_scene_offline(stack):
    agent, _ = stack
    results = run_scene(agent, chunk_regions("myonlineretail"))
    failures = [(name, detail) for name, ok, detail in results if not ok and not name.startswith(QUALITY_PREFIX)]
    assert failures == []


def test_each_question_leaves_one_trace_in_atlas(stack):
    agent, database = stack
    question = "Can I return a jacket bought in Europe?"
    turn = agent.ask("CUS-0001", "trace-session", question)
    trace = database[db.AGENT_TRACES].find_one({"sessionId": "trace-session"})
    assert str(trace["_id"]) == turn["trace_id"]
    assert trace["totalMs"] > 0 and all(step["ms"] >= 0 for step in trace["steps"])
    assert trace["route"] == turn["route"] and trace["region"] == "EU"
    assert question not in str(trace) and turn["reply"] not in str(trace)
    assert turn["trace"][-1]["collection"] == db.AGENT_TRACES
    node_names = [node["node"] for node in trace["nodes"]]
    assert len(node_names) == len(set(node_names))
    assert sum(node["ms"] for node in trace["nodes"]) <= trace["totalMs"]


def test_ttl_index_expires_traces(stack):
    _, database = stack
    ttl = [index for index in database[db.AGENT_TRACES].list_indexes() if "expireAfterSeconds" in index]
    assert [index["key"] for index in ttl] == [{"at": 1}]


def test_rows_add_up_to_no_more_than_their_node(stack):
    agent, database = stack
    agent.ask("CUS-0001", "rows-session", "Please contact me by whatsapp")
    turn = agent.ask("CUS-0001", "rows-session", "Forget my preferences")
    assert turn["route"] == Route.FORGET
    trace = database[db.AGENT_TRACES].find_one({"_id": ObjectId(turn["trace_id"])})
    node_ms = {node["node"]: node["ms"] for node in trace["nodes"]}
    for name, limit in node_ms.items():
        rows = sum(step["ms"] for step in trace["steps"] if step["node"] == name)
        assert rows <= limit + 0.2, name  # each row is rounded to 0.1 ms
    assert sum(step["ms"] for step in trace["steps"]) <= trace["totalMs"]


def test_visitors_playing_the_same_customer_keep_their_facts_apart(stack):
    """Two phones pick Ana: each sees only what it told the agent; the projector sees neither."""
    agent, database = stack
    agent.ask("CUS-0021", "it-phone-a", "Please contact me by whatsapp", visitor_id="phone-a")
    agent.ask("CUS-0021", "it-phone-b", "Please contact me by phone", visitor_id="phone-b")
    phone_a = agent.ask("CUS-0021", "it-phone-a2", "How should you contact me?", visitor_id="phone-a")
    phone_b = agent.ask("CUS-0021", "it-phone-b2", "How should you contact me?", visitor_id="phone-b")
    projector = agent.ask("CUS-0021", "it-stage", "How should you contact me?")
    assert phone_a["facts"] == {"contact_channel": "whatsapp"}
    assert phone_b["facts"] == {"contact_channel": "phone"}
    assert projector["facts"] == {}


def test_a_visitor_forgets_only_their_own_facts(stack):
    agent, database = stack
    agent.ask("CUS-0022", "it-stage-save", "Please contact me by email")
    agent.ask("CUS-0022", "it-phone-save", "Please contact me by whatsapp", visitor_id="phone-c")
    forgot = agent.ask("CUS-0022", "it-phone-forget", "Forget my preferences", visitor_id="phone-c")
    assert forgot["route"] == Route.FORGET and forgot["facts"] == {}
    projector = agent.ask("CUS-0022", "it-stage-ask", "How should you contact me?")
    assert projector["facts"] == {"contact_channel": "email"}
