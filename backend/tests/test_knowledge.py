"""Knowledge base chunking and the embedding cache key."""

from copilot.embeddings import cache_key
from copilot.knowledge import embedding_input, load_chunks


def test_one_chunk_per_section_with_filter_metadata():
    chunks = load_chunks("myonlineretail")
    assert len(chunks) == 28
    assert len({c["_id"] for c in chunks}) == len(chunks)
    for chunk in chunks:
        assert chunk["region"] in {"GLOBAL", "US", "EU", "LATAM", "APAC"}
        assert chunk["topic"] and chunk["docType"] and chunk["text"] and chunk["section"]
        assert "## " not in chunk["text"]


def test_cache_key_changes_with_model_dimensions_or_text():
    chunk = load_chunks("myonlineretail")[0]
    text = embedding_input(chunk)
    base = cache_key("m", 1536, text)
    assert base == cache_key("m", 1536, text)
    assert base != cache_key("m2", 1536, text)
    assert base != cache_key("m", 512, text)
    assert base != cache_key("m", 1536, text + " ")
