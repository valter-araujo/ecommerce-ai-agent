"""Episodic memory: the topic of each question, counted next to the customer's facts."""

import pytest
from langgraph.store.memory import InMemoryStore

from copilot.graph.nodes import context_block
from copilot.memory.long_term import LongTermMemory, MemoryOwner
from copilot.memory.topics import RECENT_TOPICS, TOPICS_LIMIT, Topic, topic_of, with_topic
from copilot.routes import Route
from copilot.tools.guardrails import RECALL_REASON, route_by_rules

ANA = MemoryOwner("myonlineretail", "CUS-0020", "visitor-a")


class AuditLog:
    """memory_audit as the tests need it: insert_one, and every document back."""

    def __init__(self):
        self.documents = []

    def insert_one(self, document: dict) -> None:
        self.documents.append(document)


@pytest.fixture
def memory() -> LongTermMemory:
    """LongTermMemory on an in-process store: the same calls MongoDBStore answers in Atlas."""
    long_term = LongTermMemory.__new__(LongTermMemory)
    long_term.store = InMemoryStore()
    long_term.audit = AuditLog()
    long_term.semantic, long_term.semantic_status = None, "off: test"
    return long_term


@pytest.mark.parametrize(
    "text, topic",
    [
        ("Quanto tempo leva a entrega para a minha região?", Topic("delivery_time")),
        ("Como funciona a troca?", Topic("exchanges")),
        ("How do returns work?", Topic("returns")),
        ("¿Cuánto tarda la entrega a mi región?", Topic("delivery_time")),
        ("Where is my order ORD-100006?", Topic("order", "ORD-100006")),
        ("Onde está meu pedido?", Topic("order")),
        ("Prefiro ser avisado por WhatsApp", Topic("preference")),
    ],
)
def test_the_topic_comes_from_the_route_and_the_known_words(text, topic):
    route, reason = route_by_rules(text)
    assert topic_of(route, reason, text) == topic


def test_refusals_and_questions_about_the_conversation_have_no_topic():
    assert topic_of(Route.REFUSE, "write_request", "Cancele meu pedido ORD-199001") is None
    assert topic_of(Route.DIRECT, RECALL_REASON, "resuma nossa conversa") is None


def test_a_repeated_topic_is_counted_and_moves_first():
    topics = with_topic([], Topic("returns"), "2026-12-18")
    topics = with_topic(topics, Topic("order", "ORD-1"), "2026-12-18")
    topics = with_topic(topics, Topic("returns"), "2026-12-19")

    assert topics[0] == {"topic": "returns", "ref": None, "count": 2, "last": "2026-12-19"}
    assert [entry["topic"] for entry in topics] == ["returns", "order"]


def test_only_the_latest_topics_are_kept():
    topics = []
    for number in range(TOPICS_LIMIT + 2):
        topics = with_topic(topics, Topic("order", f"ORD-{number}"), "2026-12-19")

    assert len(topics) == TOPICS_LIMIT
    assert topics[0]["ref"] == f"ORD-{TOPICS_LIMIT + 1}"


def test_topics_live_beside_the_facts_but_are_not_facts(memory):
    memory.remember(ANA, "contact_channel", "whatsapp", "t1")
    assert memory.note_topic(ANA, Topic("returns"), "2026-12-19", "t1") == "create"
    assert memory.note_topic(ANA, Topic("returns"), "2026-12-19", "t2") == "update"

    assert memory.load(ANA) == {"contact_channel": "whatsapp"}
    assert memory.recent_topics(ANA)[0]["count"] == 2
    assert [row[0] for row in memory.dated(ANA)] == ["contact_channel"]


def test_only_the_first_time_of_a_topic_is_audited(memory):
    memory.note_topic(ANA, Topic("returns"), "2026-12-19", "t1")
    memory.note_topic(ANA, Topic("returns"), "2026-12-19", "t1")

    audited = [entry for entry in memory.audit.documents if entry["key"] == RECENT_TOPICS]
    assert [(entry["op"], entry["after"], entry["reason"]) for entry in audited] == [("create", "returns", "episode")]


def test_forget_deletes_the_topics_and_counts_only_the_preferences(memory):
    memory.remember(ANA, "contact_channel", "whatsapp", "t1")
    memory.note_topic(ANA, Topic("returns"), "2026-12-19", "t1")

    forgotten = memory.forget_all(ANA, "t2")

    assert forgotten.count == 1
    assert memory.recent_topics(ANA) == []


def test_each_visitor_has_topics_of_their_own(memory):
    memory.note_topic(ANA, Topic("returns"), "2026-12-19", "t1")

    assert memory.recent_topics(MemoryOwner("myonlineretail", "CUS-0020", "visitor-b")) == []


def test_the_llm_reads_the_topics_in_the_context():
    state = {
        "customer": {"_id": "CUS-0020", "displayName": "Ana Souza", "region": "LATAM", "tier": "plus"},
        "route": Route.DIRECT,
        "topics": [{"topic": "returns", "ref": None, "count": 3, "last": "2026-12-19"}],
    }

    expected = "Earlier topics of this customer, this and previous visits: returns (asked 3 times, last 2026-12-19)"
    assert expected in context_block(state)


def test_the_count_of_a_topic_never_reads_like_a_size():
    """gpt-4o-mini read "sizing 1x" as «your size is 1x» in 8 answers of 18 (Mac, 19/12)."""
    state = {
        "customer": {"_id": "CUS-0003", "displayName": "Ethan Carter", "region": "US", "tier": "standard"},
        "route": Route.DIRECT,
        "topics": [{"topic": "sizing", "ref": None, "count": 1, "last": "2026-12-19"}],
    }

    block = context_block(state)

    assert "sizing (asked 1 time, last 2026-12-19)" in block
    assert "1x" not in block
