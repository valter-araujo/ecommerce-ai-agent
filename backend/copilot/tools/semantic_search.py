"""Atlas Vector Search over knowledge_documents, with filters and a score floor."""

from pymongo.collection import Collection

from copilot.indexes import KNOWLEDGE_VECTOR_INDEX

GLOBAL_REGION = "GLOBAL"  # policies that apply to every region
CANDIDATES_PER_RESULT = 10  # the ANN search explores 10x the results it keeps


def regions_for(region: str) -> list[str]:
    """A customer sees the policies of their own region plus the global ones."""
    return [region, GLOBAL_REGION]


def search_knowledge(collection: Collection, query_vector: list[float], tenant_id: str, region: str,
                     limit: int, min_score: float) -> tuple[list[dict], list[dict]]:
    """Returns (kept, all_hits). kept = hits at or above min_score."""
    pipeline = [
        {"$vectorSearch": {
            "index": KNOWLEDGE_VECTOR_INDEX,
            "path": "embedding",
            "queryVector": query_vector,
            "numCandidates": limit * CANDIDATES_PER_RESULT,
            "limit": limit,
            "filter": {"tenantId": tenant_id, "region": {"$in": regions_for(region)}},
        }},
        {"$project": {"_id": 1, "source": 1, "section": 1, "region": 1, "text": 1,
                      "score": {"$meta": "vectorSearchScore"}}},
    ]
    hits = list(collection.aggregate(pipeline))
    return [h for h in hits if h["score"] >= min_score], hits
