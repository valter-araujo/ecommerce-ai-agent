"""Semantic recall of long-term facts: what is embedded, the index, the order the LLM reads, and the fallbacks."""

from types import SimpleNamespace
from unittest.mock import MagicMock

from pydantic import SecretStr

from copilot.config import Settings
from copilot.graph.nodes import most_relevant_first, recall_event
from copilot.memory.long_term import LongTermMemory, MemoryOwner, Recall, RelevantFact
from copilot.memory.semantic import (
    MEMORY_VECTOR_INDEX,
    TEXT_FIELD,
    fact_text,
    memory_embeddings,
    memory_index_config,
    memory_search_indexes,
)
from tests.fakes import hashing_embed

OWNER = MemoryOwner("myonlineretail", "CUS-0020", "visitor-a")


class FakeEmbeddings:
    def embed_documents(self, texts):
        return [hashing_embed(text, 8) for text in texts]

    def embed_query(self, text):
        return hashing_embed(text, 8)


class FailingStore:
    def search(self, *args, **kwargs):
        raise ConnectionError("voyage down")

    def put(self, *args, **kwargs):
        raise ConnectionError("voyage down")


def memory_with(semantic) -> LongTermMemory:
    memory = LongTermMemory(MagicMock())
    memory.embedding_model = "voyage-4" if semantic else None
    memory.store = MagicMock()
    memory.semantic = semantic
    memory.semantic_status = "on" if semantic else "off: no Voyage key"
    return memory


def test_the_embedded_text_names_the_fact_type():
    assert fact_text("clothing_size", "m") == "clothing size: m"


def test_the_index_definition_matches_what_the_store_queries():
    config = memory_index_config(FakeEmbeddings(), 1024)
    [index] = memory_search_indexes(1024)
    fields = index["definition"]["fields"]
    assert index["name"] == config["name"] == MEMORY_VECTOR_INDEX
    assert fields[0] == {"type": "vector", "path": "embedding", "numDimensions": 1024, "similarity": "cosine"}
    assert {"type": "filter", "path": "namespace_prefix"} in fields
    assert config["fields"] == [TEXT_FIELD]


def test_no_voyage_key_or_a_replay_keeps_semantic_recall_off():
    assert memory_embeddings(Settings()) is None
    replay = Settings(voyage_api_key=SecretStr("al-test"), llm_mode="replay")
    assert memory_embeddings(replay) is None
    live = memory_embeddings(Settings(voyage_api_key=SecretStr("al-test")))
    assert live.model == "voyage-4" and live.output_dimension == 1024


def test_without_embeddings_the_memory_only_lists_facts():
    recall = memory_with(None).recall(OWNER, "which size?", 3)
    assert recall.facts == [] and recall.status.startswith("off")


def test_recall_returns_the_closest_facts_with_their_score():
    item = SimpleNamespace(key="clothing_size", value={"value": "m"}, score=0.81234)
    semantic = MagicMock()
    semantic.search.return_value = [item]
    recall = memory_with(semantic).recall(OWNER, "which coat size?", 3)
    semantic.search.assert_called_once_with(OWNER.namespace(), query="which coat size?", limit=3)
    assert recall.facts == [RelevantFact("clothing_size", "m", 0.812)] and recall.status == "on"
    assert recall.embedding_model == "voyage-4"


def test_a_failed_recall_does_not_stop_the_turn():
    recall = memory_with(FailingStore()).recall(OWNER, "which size?", 3)
    assert recall.facts == [] and recall.status == "off: ConnectionError"


def test_a_fact_is_embedded_with_its_text_when_saved():
    semantic = MagicMock()
    memory = memory_with(semantic)
    memory.save(OWNER.namespace(), "clothing_size", {"value": "m", "source_thread": "t"})
    semantic.put.assert_called_once_with(
        OWNER.namespace(), "clothing_size", {"value": "m", "source_thread": "t", TEXT_FIELD: "clothing size: m"}
    )
    memory.store.put.assert_not_called()


def test_if_voyage_fails_the_fact_is_still_saved_without_a_vector():
    memory = memory_with(FailingStore())
    memory.save(OWNER.namespace(), "clothing_size", {"value": "m", "source_thread": "t"})
    memory.store.put.assert_called_once_with(OWNER.namespace(), "clothing_size", {"value": "m", "source_thread": "t"})


def test_the_llm_reads_the_relevant_facts_first_and_keeps_the_rest():
    facts = {"contact_channel": "email", "preferred_language": "english", "clothing_size": "m"}
    ordered = most_relevant_first(facts, [RelevantFact("clothing_size", "m", 0.8)])
    assert list(ordered) == ["clothing_size", "contact_channel", "preferred_language"]
    assert ordered == facts


def test_the_atlas_io_row_shows_the_vector_search():
    recall = Recall([RelevantFact("clothing_size", "m", 0.8)], "on", 41.0, "voyage-4")
    row = recall_event("myonlineretail/CUS-0020/facts", recall)
    assert row["detail"]["stage"] == "$vectorSearch"
    assert row["detail"]["index"] == MEMORY_VECTOR_INDEX
    assert row["detail"]["hits"] == [{"key": "clothing_size", "score": 0.8}]
    assert row["ms"] == 41.0
    assert row["detail"]["embedding_provider"] == "Voyage AI"
    assert row["detail"]["embedding_model"] == "voyage-4"


def test_without_voyage_the_row_names_no_embedding_model():
    row = recall_event("myonlineretail/CUS-0020/facts", Recall([], "off: no Voyage key", 0.0))
    assert "embedding_model" not in row["detail"]


def test_semantic_store_starts_without_listing_search_indexes():
    """Atlas refuses $listSearchIndexes to copilot_app: the store must start without asking."""
    from unittest.mock import MagicMock

    from pymongo.errors import OperationFailure

    from copilot.memory.long_term import semantic_store

    collection = MagicMock()
    collection.list_indexes.return_value = []
    collection.find.return_value = []
    collection.list_search_indexes.side_effect = OperationFailure("not authorized", code=13)
    embeddings = MagicMock()

    store, status = semantic_store(collection, embeddings, 1024)

    assert status == "on" and store is not None
    collection.list_search_indexes.assert_not_called()
