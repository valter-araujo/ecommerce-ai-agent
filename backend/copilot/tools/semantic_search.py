"""Atlas Vector Search over knowledge_documents, with filters and a score floor."""

from dataclasses import dataclass

from pymongo.collection import Collection

from copilot.indexes import KNOWLEDGE_VECTOR_INDEX
from copilot.knowledge import DEFAULT_LOCALE, TRANSLATION_LOCALES

GLOBAL_REGION = "GLOBAL"  # policies that apply to every region
CANDIDATES_PER_RESULT = 10  # the ANN search explores 10x the results it keeps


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

    @property
    def num_candidates(self) -> int:
        return self.limit * CANDIDATES_PER_RESULT


@dataclass
class SearchResult:
    kept: list[dict]  # hits at or above the score floor: the only ones the LLM sees
    hits: list[dict]  # every hit, shown in the trace


def search_knowledge(collection: Collection, query_vector: list[float], query: KnowledgeQuery) -> SearchResult:
    pipeline = [
        {
            "$vectorSearch": {
                "index": KNOWLEDGE_VECTOR_INDEX,
                "path": "embedding",
                "queryVector": query_vector,
                "numCandidates": query.num_candidates,
                "limit": query.limit,
                "filter": query.filter,
            }
        },
        {
            "$project": {
                "_id": 1,
                "source": 1,
                "section": 1,
                "region": 1,
                "locale": 1,
                "inspiredBy": 1,
                "text": 1,
                "score": {"$meta": "vectorSearchScore"},
            }
        },
    ]
    hits = list(collection.aggregate(pipeline))
    return SearchResult(kept=[hit for hit in hits if hit["score"] >= query.min_score], hits=hits)
