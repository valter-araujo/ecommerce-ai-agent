"""Execution plan summaries (DIF-05), on explain documents shaped like the server's."""

from types import SimpleNamespace

from copilot.explain import NATURAL_ORDER, FindQuery, PlanSummary, summarize
from copilot.tools.orders_lookup import orders_filter
from scripts.explain_queries import ExplainedRead, agent_reads_without_index, shell_form

STATS = {"nReturned": 5, "totalKeysExamined": 5, "totalDocsExamined": 5, "executionTimeMillis": 1}
INDEX_NAME = "customerId_1_placedAt_-1"


def explain_document(winning_plan: dict, stats: dict = STATS) -> dict:
    return {"queryPlanner": {"winningPlan": winning_plan}, "executionStats": stats}


def test_classic_plan_finds_the_index_scan_under_fetch_and_limit():
    plan = {
        "stage": "LIMIT",
        "inputStage": {"stage": "FETCH", "inputStage": {"stage": "IXSCAN", "indexName": INDEX_NAME}},
    }

    summary = summarize(explain_document(plan))

    assert summary == PlanSummary("IXSCAN", INDEX_NAME, keys_examined=5, docs_examined=5, returned=5, millis=1)
    assert summary.uses_index


def test_slot_based_plan_is_read_under_query_plan():
    plan = {"queryPlan": {"stage": "FETCH", "inputStage": {"stage": "IXSCAN", "indexName": INDEX_NAME}}}

    assert summarize(explain_document(plan)).index == INDEX_NAME


def test_index_scan_inside_a_branching_stage_is_found():
    plan = {"stage": "SORT_MERGE", "inputStages": [{"stage": "IXSCAN", "indexName": "_id_"}]}

    assert summarize(explain_document(plan)).index == "_id_"


def test_collection_scan_does_not_count_as_index():
    plan = {"stage": "SORT", "inputStage": {"stage": "COLLSCAN"}}
    stats = {**STATS, "totalKeysExamined": 0, "totalDocsExamined": 300}

    summary = summarize(explain_document(plan, stats))

    assert not summary.uses_index and summary.index is None
    assert "COLLSCAN · keys examined 0 · docs examined 300" in summary.describe()


def test_explain_command_carries_only_what_the_find_sets():
    collection = SimpleNamespace(name="orders")
    query = FindQuery(collection, {"customerId": "CUS-0001"}, sort={"placedAt": -1}, limit=5, hint=NATURAL_ORDER)

    assert query.explain_command() == {
        "find": "orders",
        "filter": {"customerId": "CUS-0001"},
        "sort": {"placedAt": -1},
        "limit": 5,
        "hint": {"$natural": 1},
    }


def test_orders_filter_always_carries_the_session_customer():
    customer = {"_id": "CUS-0001", "tenantId": "myonlineretail"}

    assert orders_filter(customer, "where is ord-000123?") == {
        "tenantId": "myonlineretail",
        "customerId": "CUS-0001",
        "_id": {"$in": ["ORD-000123"]},
    }


def test_forced_collection_scan_shown_for_contrast_is_not_a_failure():
    collection = SimpleNamespace(name="orders")
    index_scan = PlanSummary("IXSCAN", INDEX_NAME, 5, 5, 5, 0)
    collection_scan = PlanSummary("COLLSCAN", None, 0, 300, 5, 0)
    plans = [
        (ExplainedRead("agent read", FindQuery(collection, {}), made_by_agent=True), index_scan),
        (ExplainedRead("contrast", FindQuery(collection, {}), made_by_agent=False), collection_scan),
        (ExplainedRead("slow agent read", FindQuery(collection, {}), made_by_agent=True), collection_scan),
    ]

    assert agent_reads_without_index(plans) == ["slow agent read"]


def test_shell_form_shows_sort_limit_and_hint_to_paste_in_atlas():
    collection = SimpleNamespace(name="orders")
    query = FindQuery(collection, {"customerId": "CUS-0001"}, sort={"placedAt": -1}, limit=5, hint=NATURAL_ORDER)

    assert shell_form(query) == (
        'db.orders.find({"customerId": "CUS-0001"}).sort({"placedAt": -1}).limit(5).hint({"$natural": 1})'
    )
