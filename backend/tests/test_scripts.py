"""Pure helpers of the scripts (no Atlas, no LLM)."""

from copilot.indexes import search_indexes
from scripts.check_env import redact
from scripts.create_indexes import contains


def test_contains_ignores_defaults_added_by_atlas():
    wanted = {"mappings": {"dynamic": False, "fields": {"text": {"type": "string"}}}}
    server = {"mappings": {"dynamic": False, "fields": {"text": {"type": "string", "store": True}}}}
    assert contains(server, wanted)
    assert not contains({"mappings": {"dynamic": True}}, wanted)


def test_vector_index_declares_the_planned_filters():
    vector = next(ix for ix in search_indexes(1536) if ix["type"] == "vectorSearch")
    fields = vector["definition"]["fields"]
    assert fields[0] == {"type": "vector", "path": "embedding", "numDimensions": 1536, "similarity": "cosine"}
    assert {f["path"] for f in fields[1:]} == {"tenantId", "region", "topic", "docType", "locale"}


def test_redact_hides_credentials():
    text = redact("failed: mongodb+srv://copilot_app:s3cret@cluster0.example.net/")
    assert "s3cret" not in text and "copilot_app" not in text
