"""«Minha conta»: one preference forgotten and audited, facts listed newest first, only existing fields."""

from dataclasses import dataclass
from datetime import UTC, datetime

from copilot.memory.long_term import LongTermMemory, MemoryOwner, Origin
from copilot.my_account import preference_rows
from copilot.roles import Channel

ANA = MemoryOwner("myonlineretail", "CUS-0020", "phone-a")


@dataclass
class Item:
    key: str
    value: dict
    updated_at: datetime


class FakeStore:
    def __init__(self, items: list[Item]):
        self.items = {item.key: item for item in items}

    def get(self, namespace, key):
        return self.items.get(key)

    def delete(self, namespace, key):
        self.items.pop(key)

    def search(self, namespace, limit):
        return list(self.items.values())


class FakeAudit:
    def __init__(self):
        self.documents = []

    def insert_one(self, document):
        self.documents.append(document)


def memory_with(*items: Item) -> LongTermMemory:
    memory = LongTermMemory.__new__(LongTermMemory)
    memory.store = FakeStore(list(items))
    memory.audit = FakeAudit()
    return memory


def test_forget_deletes_one_fact_and_audits_it_as_the_users_request():
    memory = memory_with(Item("contact_channel", {"value": "whatsapp"}, datetime(2026, 12, 18, tzinfo=UTC)))
    assert memory.forget(ANA, "contact_channel", Origin("CUS-0020:account", Channel.WEB)) is True
    assert memory.store.items == {}
    [audit] = memory.audit.documents
    assert (audit["op"], audit["key"], audit["before"], audit["reason"]) == (
        "delete",
        "contact_channel",
        "whatsapp",
        "user_request",
    )
    assert audit["namespace"] == "myonlineretail/CUS-0020/visitors/phone-a/facts"


def test_forget_without_the_fact_writes_nothing():
    memory = memory_with()
    assert memory.forget(ANA, "shoe_size", Origin("CUS-0020:account", Channel.WEB)) is False
    assert memory.audit.documents == []


def test_preferences_come_newest_first_with_dates():
    memory = memory_with(
        Item("shoe_size", {"value": "38"}, datetime(2026, 12, 10, tzinfo=UTC)),
        Item("contact_channel", {"value": "whatsapp"}, datetime(2026, 12, 18, tzinfo=UTC)),
    )
    rows = preference_rows(memory.dated(ANA))
    assert [row["key"] for row in rows] == ["contact_channel", "shoe_size"]
    assert rows[0] == {"key": "contact_channel", "value": "whatsapp", "at": "2026-12-18T00:00:00+00:00"}
