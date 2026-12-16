"""Knowledge base chunking, the English/pt-BR pairs and the embedding cache key."""

import pytest

from copilot.embeddings import cache_key
from copilot.knowledge import KNOWLEDGE_DIR, embedding_input, english_files, load_chunks, translated_chunks

CHUNKS_PER_LOCALE = 70
REGIONS = {"GLOBAL", "US", "EU", "LATAM", "APAC"}
SAME_IN_EVERY_LANGUAGE = ("region", "topic", "docType", "inspiredBy")


def chunks_by_locale(locale: str) -> list[dict]:
    return [chunk for chunk in load_chunks("myonlineretail") if chunk["locale"] == locale]


def test_one_chunk_per_section_with_filter_metadata():
    chunks = load_chunks("myonlineretail")
    assert len(chunks) == 2 * CHUNKS_PER_LOCALE
    assert len({c["_id"] for c in chunks}) == len(chunks)
    for chunk in chunks:
        assert chunk["region"] in REGIONS
        assert chunk["topic"] and chunk["docType"] and chunk["text"] and chunk["section"]
        assert "## " not in chunk["text"]


def test_every_english_chunk_has_a_portuguese_pair_with_the_same_metadata():
    english = chunks_by_locale("en")
    portuguese = {chunk["_id"]: chunk for chunk in chunks_by_locale("pt-BR")}
    assert len(english) == len(portuguese) == CHUNKS_PER_LOCALE
    for chunk in english:
        pair = portuguese[f"pt-BR/{chunk['_id']}"]
        assert [pair.get(field) for field in SAME_IN_EVERY_LANGUAGE] == [
            chunk.get(field) for field in SAME_IN_EVERY_LANGUAGE
        ]
        assert pair["text"] != chunk["text"]


def test_english_ids_used_by_the_smoke_test_are_stable():
    ids = {chunk["_id"] for chunk in chunks_by_locale("en")}
    assert "returns-eu#extended-window-for-outerwear-in-the-eu" in ids


def test_a_translation_with_a_missing_section_is_rejected(tmp_path):
    english_file = english_files(KNOWLEDGE_DIR)[0]
    english = [chunk for chunk in load_chunks("t") if chunk["_id"].startswith(f"{english_file.stem}#")]
    partial = tmp_path / english_file.name
    raw = (KNOWLEDGE_DIR / "pt-BR" / english_file.name).read_text(encoding="utf-8")
    partial.write_text(raw.rsplit("\n## ", 1)[0] + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="sections"):
        translated_chunks(partial, english, "pt-BR")


def test_cache_key_changes_with_model_dimensions_or_text():
    chunk = load_chunks("myonlineretail")[0]
    text = embedding_input(chunk)
    base = cache_key("m", 1536, text)
    assert base == cache_key("m", 1536, text)
    assert base != cache_key("m2", 1536, text)
    assert base != cache_key("m", 512, text)
    assert base != cache_key("m", 1536, text + " ")
