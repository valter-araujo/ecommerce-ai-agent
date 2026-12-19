"""Semantic retrieval of long-term facts: Atlas Vector Search over agent_memories, Voyage AI embeddings.

MongoDBStore embeds each fact when it is saved and, given a question, runs $vectorSearch filtered by the
fact owner's namespace, so a visitor never reaches another visitor's facts. The vectors come from Voyage AI
(voyage-4) through a model API key created in Atlas (endpoint ai.mongodb.com). The knowledge base keeps
its own OpenAI embeddings: the two vector spaces never meet.

Off when there is no Voyage key or the agent replays a recording (rehearsals run offline): the long-term
memory then only lists the owner's facts, as before.
"""

from langchain_core.embeddings import Embeddings
from langchain_voyageai import VoyageAIEmbeddings
from langgraph.store.mongodb import VectorIndexConfig, create_vector_index_config

from copilot.config import Settings

MEMORY_VECTOR_INDEX = "memory_vector"
EMBEDDING_PROVIDER = "Voyage AI"  # through Atlas: model API key, endpoint ai.mongodb.com
EMBEDDING_FIELD = "embedding"  # written by MongoDBStore next to the fact
NAMESPACE_FILTER = "namespace_prefix"  # written by MongoDBStore: the owner's namespace, joined by "/"
TEXT_FIELD = "text"  # the sentence that is embedded, kept in the fact's value


def fact_text(fact_type: str, value: str) -> str:
    """What gets embedded: the fact as a short phrase ("clothing size: m"), so its meaning is in the vector."""
    return f"{fact_type.replace('_', ' ')}: {value}"


def memory_embeddings(settings: Settings) -> Embeddings | None:
    if settings.voyage_api_key is None or settings.llm_mode == "replay":
        return None
    return VoyageAIEmbeddings(
        model=settings.memory_embedding_model,
        api_key=settings.voyage_api_key.get_secret_value(),
        output_dimension=settings.memory_embedding_dimensions,
    )


def memory_index_config(embeddings: Embeddings, dimensions: int) -> VectorIndexConfig:
    """The same index memory_search_indexes() defines; MongoDBStore only checks it exists."""
    return create_vector_index_config(
        dims=dimensions,
        embed=embeddings,
        fields=[TEXT_FIELD],
        name=MEMORY_VECTOR_INDEX,
        relevance_score_fn="cosine",
        embedding_key=EMBEDDING_FIELD,
    )


def memory_search_indexes(dimensions: int) -> list[dict]:
    """Atlas Vector Search definition on agent_memories; scripts/create_indexes.py creates it as seed_admin."""
    return [
        {
            "name": MEMORY_VECTOR_INDEX,
            "type": "vectorSearch",
            "definition": {
                "fields": [
                    {"type": "vector", "path": EMBEDDING_FIELD, "numDimensions": dimensions, "similarity": "cosine"},
                    # $vectorSearch pre-filters on the owner's namespace: one customer, or one visitor of it.
                    {"type": "filter", "path": NAMESPACE_FILTER},
                ]
            },
        }
    ]
