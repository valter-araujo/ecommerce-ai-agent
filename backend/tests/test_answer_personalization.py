"""The agent uses what it remembers about the customer, and only that."""

from copilot.llm import ANSWER_RULES


def test_answer_is_told_to_personalize_from_memory_without_inventing():
    rules = ANSWER_RULES.format(voice="", language="English")

    assert "saved preferences and what they said earlier in this conversation to personalize" in rules
    assert "Never assume a preference that is not there" in rules
    assert "never repeat the customer's contact details" in rules
    assert "Answer only from the CONTEXT" in rules
