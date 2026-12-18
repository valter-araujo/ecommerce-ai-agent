"""Whose facts: one namespace per visitor, the customer's own for the projector."""

from copilot.memory.long_term import MemoryOwner

ANA = {"tenantId": "myonlineretail", "_id": "CUS-0020"}


def test_projector_keeps_the_customer_namespace():
    assert MemoryOwner.of(ANA).namespace() == ("myonlineretail", "CUS-0020", "facts")


def test_each_visitor_has_a_namespace_of_their_own():
    first = MemoryOwner.of(ANA, "visitor-a").namespace()
    second = MemoryOwner.of(ANA, "visitor-b").namespace()
    assert first == ("myonlineretail", "CUS-0020", "visitors", "visitor-a", "facts")
    assert first != second


def test_the_projector_namespace_is_not_a_prefix_of_a_visitor_namespace():
    """MongoDBStore.search matches by prefix: the projector must never list a visitor's facts."""
    projector = MemoryOwner.of(ANA).namespace()
    visitor = MemoryOwner.of(ANA, "visitor-a").namespace()
    assert visitor[: len(projector)] != projector
