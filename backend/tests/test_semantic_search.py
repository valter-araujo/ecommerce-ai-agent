"""The $vectorSearch pre-filter (tenant, region, screen language) and the two-stage retrieval with $rerank."""

import pytest
from langchain_core.messages import HumanMessage
from pymongo.errors import OperationFailure

from copilot import db
from copilot.config import Settings
from copilot.graph.nodes import CopilotNodes, Deps, retrieve_detail
from copilot.tools.semantic_search import (
    KnowledgeQuery,
    Rerank,
    SearchResult,
    knowledge_locale,
    rerank_pipeline,
    search_knowledge_reranked,
)


def test_portuguese_screen_reads_portuguese_chunks():
    assert knowledge_locale("pt-BR") == "pt-BR"


def test_other_screen_languages_read_english_chunks():
    assert [knowledge_locale(locale) for locale in ("en", "es", None)] == ["en", "en", "en"]


def test_filter_has_tenant_region_and_locale():
    query = KnowledgeQuery(tenant_id="t", region="EU", limit=4, min_score=0.72, locale="pt-BR")
    assert query.filter == {"tenantId": "t", "region": {"$in": ["EU", "GLOBAL"]}, "locale": "pt-BR"}


# Two-stage retrieval: $vectorSearch then Atlas Native Reranking, with the plain search as fallback.
QUERY = KnowledgeQuery(tenant_id="t", region="EU", limit=4, min_score=0.72, locale="en")
RERANK = Rerank(model="rerank-3-lite", candidates=20, min_score=0.60)


class FakeKnowledge:
    """aggregate() answers the rerank pipeline with rerank_hits (or raises), the plain one with vector_hits."""

    def __init__(self, rerank_hits=None, vector_hits=(), failure=None):
        self.rerank_hits, self.vector_hits, self.failure = rerank_hits or [], list(vector_hits), failure
        self.calls = []

    def aggregate(self, pipeline, **options):
        self.calls.append((pipeline, options))
        if any("$rerank" in stage for stage in pipeline):
            if self.failure:
                raise self.failure
            return iter(self.rerank_hits)
        return iter(self.vector_hits)


def test_rerank_pipeline_sends_twenty_candidates_and_keeps_four():
    pipeline = rerank_pipeline([0.1], "Can I return a coat?", QUERY, RERANK)
    vector, _, rerank, _, limit = pipeline
    assert vector["$vectorSearch"]["limit"] == 20 and vector["$vectorSearch"]["numCandidates"] == 200
    assert vector["$vectorSearch"]["filter"] == QUERY.filter
    assert rerank["$rerank"] == {
        "query": {"text": "Can I return a coat?"},
        "path": ["source", "section", "text"],
        "numDocsToRerank": 20,
        "model": "rerank-3-lite",
    }
    assert limit == {"$limit": 4}


def test_floor_applies_to_the_rerank_score():
    hits = [{"_id": "a", "score": 0.81, "vectorScore": 0.70}, {"_id": "b", "score": 0.40, "vectorScore": 0.80}]
    knowledge = FakeKnowledge(rerank_hits=hits)
    result = search_knowledge_reranked(knowledge, [0.1], "q", QUERY, RERANK)
    assert result.reranked and [hit["_id"] for hit in result.kept] == ["a"]
    assert knowledge.calls[0][1] == {"maxTimeMS": 3000}


@pytest.mark.parametrize("code", [40324, 50])  # unknown stage (setting off), time limit exceeded
def test_rerank_failure_falls_back_to_the_vector_search(code):
    vector_hits = [{"_id": "a", "score": 0.80}, {"_id": "b", "score": 0.70}]
    knowledge = FakeKnowledge(vector_hits=vector_hits, failure=OperationFailure("boom", code=code))
    result = search_knowledge_reranked(knowledge, [0.1], "q", QUERY, RERANK)
    assert not result.reranked and result.rerank_error.startswith(f"{code}:")
    assert [hit["_id"] for hit in result.kept] == ["a"]  # the vector floor (0.72) again


def test_trace_shows_both_scores_and_the_rerank_stage():
    knowledge = FakeKnowledge(rerank_hits=[{"_id": "a", "score": 0.812, "vectorScore": 0.7011}])
    detail = retrieve_detail(QUERY, RERANK, search_knowledge_reranked(knowledge, [0.1], "q", QUERY, RERANK))
    assert detail["limit"] == 20 and detail["numCandidates"] == 200 and detail["min_score"] == 0.60
    assert detail["hits"] == [{"id": "a", "score": 0.812, "kept": True, "vector_score": 0.701}]
    assert detail["rerank"] == {
        "provider": "Voyage AI",
        "model": "rerank-3-lite",
        "candidates": 20,
        "kept_top": 4,
        "status": "on",
    }


def test_trace_after_fallback_shows_the_plain_search():
    knowledge = FakeKnowledge(vector_hits=[{"_id": "a", "score": 0.8}], failure=OperationFailure("off", code=40324))
    detail = retrieve_detail(QUERY, RERANK, search_knowledge_reranked(knowledge, [0.1], "q", QUERY, RERANK))
    assert detail["limit"] == 4 and detail["min_score"] == 0.72
    assert detail["rerank"]["status"] == "fallback" and detail["rerank"]["error"].startswith("40324:")


def test_without_a_rerank_model_the_trace_has_no_rerank():
    detail = retrieve_detail(QUERY, None, SearchResult(kept=[], hits=[]))
    assert "rerank" not in detail and detail["limit"] == 4


def retrieve_detail_of_node(knowledge: FakeKnowledge) -> dict:
    deps = Deps(
        settings=Settings(_env_file=None),
        llm=None,
        embed_query=lambda text: [0.1],
        app_db={db.KNOWLEDGE: knowledge},
        retail_db=None,
        memory=None,
    )
    state = {"customer": {"tenantId": "t", "region": "EU"}, "messages": [HumanMessage("A coat?")], "trace": []}
    return CopilotNodes(deps).retrieve(state)["trace"][-1]["detail"]


def test_node_times_the_reranked_pipeline_for_the_path_view():
    detail = retrieve_detail_of_node(FakeKnowledge(rerank_hits=[{"_id": "a", "score": 0.9, "vectorScore": 0.7}]))
    assert detail["rerank"]["status"] == "on" and detail["rerank"]["ms"] >= 0


def test_node_after_fallback_has_no_rerank_time():
    knowledge = FakeKnowledge(vector_hits=[{"_id": "a", "score": 0.8}], failure=OperationFailure("off", code=40324))
    assert "ms" not in retrieve_detail_of_node(knowledge)["rerank"]
