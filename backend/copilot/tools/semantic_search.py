"""Atlas Vector Search over knowledge_documents, with filters and a score floor.

With a rerank model, retrieval has two stages in one pipeline: $vectorSearch brings the closest
candidates and Atlas Native Reranking ($rerank, Voyage AI) reorders them; the floor then applies to
the rerank score. If $rerank fails (stage off in the project, cluster without it, Voyage error or slow
answer), the same question runs the plain vector search, so a turn never fails because of it.
"""

from dataclasses import dataclass

from pymongo.collection import Collection
from pymongo.errors import OperationFailure

from copilot.indexes import KNOWLEDGE_VECTOR_INDEX
from copilot.knowledge import DEFAULT_LOCALE, TRANSLATION_LOCALES

GLOBAL_REGION = "GLOBAL"  # policies that apply to every region
CANDIDATES_PER_RESULT = 10  # the ANN search explores 10x the results it keeps
RERANK_TEXT_FIELDS = ["source", "section", "text"]  # what Voyage reads of each chunk: title, section, body
RERANK_TIMEOUT_MS = 3000  # past this, the plain vector search answers instead
CHUNK_FIELDS = {"_id": 1, "source": 1, "section": 1, "region": 1, "locale": 1, "inspiredBy": 1, "text": 1}


def regions_for(region: str) -> list[str]:
    """A customer sees the policies of their own region plus the global ones."""
    return [region, GLOBAL_REGION]


def knowledge_locale(screen_locale: str | None) -> str:
    """The knowledge base exists in English and pt-BR; any other screen language reads English."""
    return screen_locale if screen_locale in TRANSLATION_LOCALES else DEFAULT_LOCALE


@dataclass(frozen=True)
class KnowledgeQuery:
    tenant_id: str
    region: str
    limit: int
    min_score: float  # vectorSearchScore below this does not count as a source
    locale: str = DEFAULT_LOCALE  # language of the chunks searched (see knowledge_locale)

    @property
    def regions(self) -> list[str]:
        return regions_for(self.region)

    @property
    def filter(self) -> dict:
        """Pre-filter of $vectorSearch: every field here is a filter field of the vector index."""
        return {"tenantId": self.tenant_id, "region": {"$in": self.regions}, "locale": self.locale}


@dataclass(frozen=True)
class Rerank:
    model: str  # a Voyage AI rerank model offered by Atlas Native Reranking, e.g. rerank-3-lite
    candidates: int  # vector search results sent to the reranker
    min_score: float  # rerank score below this does not count as a source


@dataclass
class SearchResult:
    kept: list[dict]  # hits at or above the score floor: the only ones the LLM sees
    hits: list[dict]  # every hit, shown in the trace
    reranked: bool = False  # the hits are in rerank order and "score" is the rerank score
    rerank_error: str | None = None  # why $rerank fell back to the plain vector search


def vector_stage(query_vector: list[float], query: KnowledgeQuery, limit: int) -> dict:
    return {
        "$vectorSearch": {
            "index": KNOWLEDGE_VECTOR_INDEX,
            "path": "embedding",
            "queryVector": query_vector,
            "numCandidates": limit * CANDIDATES_PER_RESULT,
            "limit": limit,
            "filter": query.filter,
        }
    }


def search_knowledge(collection: Collection, query_vector: list[float], query: KnowledgeQuery) -> SearchResult:
    pipeline = [
        vector_stage(query_vector, query, query.limit),
        {"$project": {**CHUNK_FIELDS, "score": {"$meta": "vectorSearchScore"}}},
    ]
    hits = list(collection.aggregate(pipeline))
    return SearchResult(kept=[hit for hit in hits if hit["score"] >= query.min_score], hits=hits)


def rerank_pipeline(query_vector: list[float], question: str, query: KnowledgeQuery, rerank: Rerank) -> list[dict]:
    """Vector candidates, reordered by Voyage AI inside Atlas; keeps the vector score next to the new one."""
    return [
        vector_stage(query_vector, query, rerank.candidates),
        {"$addFields": {"vectorScore": {"$meta": "vectorSearchScore"}}},
        {
            "$rerank": {
                "query": {"text": question},
                "path": RERANK_TEXT_FIELDS,
                "numDocsToRerank": rerank.candidates,
                "model": rerank.model,
            }
        },
        {"$project": {**CHUNK_FIELDS, "vectorScore": 1, "score": {"$meta": "score"}}},
        {"$limit": query.limit},
    ]


def search_knowledge_reranked(
    collection: Collection, query_vector: list[float], question: str, query: KnowledgeQuery, rerank: Rerank
) -> SearchResult:
    """Two-stage retrieval; on any $rerank failure, the plain vector search with its own floor."""
    try:
        pipeline = rerank_pipeline(query_vector, question, query, rerank)
        hits = list(collection.aggregate(pipeline, maxTimeMS=RERANK_TIMEOUT_MS))
    except OperationFailure as failure:
        plain = search_knowledge(collection, query_vector, query)
        plain.rerank_error = f"{failure.code}: {str(failure)[:160]}"
        return plain
    kept = [hit for hit in hits if hit["score"] >= rerank.min_score]
    return SearchResult(kept=kept, hits=hits, reranked=True)
