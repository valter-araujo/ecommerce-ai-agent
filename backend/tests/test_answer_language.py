"""The agent answers in the customer's language, not only in the screen's."""

from copilot.llm import ANSWER_RULES


def test_answer_follows_the_customer_message_with_the_screen_as_fallback():
    rules = ANSWER_RULES.format(voice="", language="Spanish")

    assert "language of the customer's last message" in rules
    assert "write in Spanish" in rules
    assert "Never switch to the language of the CONTEXT" in rules
