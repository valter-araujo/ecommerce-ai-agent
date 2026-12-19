"""Pure helpers of the scripts (no Atlas, no LLM)."""

from pymongo.errors import OperationFailure

from copilot.config import Settings
from copilot.indexes import search_indexes
from scripts.check_env import check_connection, collections_covered, redact, results
from scripts.create_indexes import definition_includes


def test_definition_check_ignores_defaults_added_by_atlas():
    wanted = {"mappings": {"dynamic": False, "fields": {"text": {"type": "string"}}}}
    server = {"mappings": {"dynamic": False, "fields": {"text": {"type": "string", "store": True}}}}
    assert definition_includes(server, wanted)
    assert not definition_includes({"mappings": {"dynamic": True}}, wanted)


def test_vector_index_declares_the_planned_filters():
    vector = next(index for index in search_indexes(1536) if index["type"] == "vectorSearch")
    fields = vector["definition"]["fields"]
    assert fields[0] == {"type": "vector", "path": "embedding", "numDimensions": 1536, "similarity": "cosine"}
    assert {f["path"] for f in fields[1:]} == {"tenantId", "region", "topic", "docType", "locale"}


def test_redact_hides_credentials():
    text = redact("failed: mongodb+srv://copilot_app:s3cret@cluster0.example.net/")
    assert "s3cret" not in text and "copilot_app" not in text


def test_privilege_on_a_whole_database_covers_every_collection():
    resource = {"db": "retail_demo", "collection": ""}
    assert collections_covered(resource, "retail_demo", ["orders", "customers"]) == ["orders", "customers"]


def test_privilege_on_one_collection_covers_only_that_one():
    resource = {"db": "retail_demo", "collection": "orders"}
    assert collections_covered(resource, "retail_demo", ["orders", "customers"]) == ["orders"]
    assert collections_covered({"db": "other_db", "collection": ""}, "retail_demo", ["orders"]) == []


class AtlasRefusingLogin:
    class admin:  # noqa: N801 - mimics client.admin
        @staticmethod
        def command(name):
            raise OperationFailure("Authentication failed.", code=18)


def test_wrong_password_names_the_secret_to_save_again():
    user = Settings(_env_file=None).retail_user

    connected = check_connection(AtlasRefusingLogin(), user)

    status, check, detail = results[-1]
    assert not connected and status == "FAIL" and check == "Atlas connection (retail_ro)"
    assert "make secret NAME=mongodb_retail_ro_password" in detail and "retail_ro" in detail


class RefusingSearchIndexList:
    """copilot_app without listSearchIndexes, as the server answers it."""

    def __init__(self, *_):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def __getitem__(self, _):
        return self

    def list_search_indexes(self):
        raise OperationFailure("not authorized on retail_demo to execute command { aggregate: ... }", code=13)


def test_listing_search_indexes_refused_to_copilot_app_fails_the_check(monkeypatch):
    from scripts import check_env

    monkeypatch.setattr(check_env, "memory_embeddings", lambda settings: object())
    monkeypatch.setattr(check_env.db, "connect", RefusingSearchIndexList)

    check_env.check_memory_search_listing(Settings(_env_file=None))

    status, check, detail = results[-1]
    assert status == "FAIL" and check == "listSearchIndexes as copilot_app"
    assert "LIST_SEARCH_INDEXES@retail_demo.agent_memories" in detail
