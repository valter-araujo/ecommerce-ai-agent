"""A question about the conversation: a fixed reply when there is nothing earlier, the LLM otherwise."""

from langchain_core.messages import AIMessage, HumanMessage

from copilot.graph.nodes import fixed_answer, nothing_earlier_reply
from copilot.llm import ANSWER_RULES
from copilot.routes import Route
from copilot.tools.guardrails import RECALL_REASON


def recall_state(*messages, facts=None, locale="pt-BR") -> dict:
    return {
        "messages": list(messages),
        "route": Route.DIRECT,
        "route_reason": RECALL_REASON,
        "facts": facts or {},
        "locale": locale,
        "trace": [],
    }


def test_a_new_conversation_says_it_just_started_without_the_llm():
    update = fixed_answer(recall_state(HumanMessage("sobre o que falamos anteriormente")))

    assert update["reply"].startswith("Esta conversa começou agora")
    assert update["trace"][-1]["detail"] == {"reason": "no_earlier_messages"}


def test_a_conversation_with_earlier_messages_goes_to_the_llm():
    earlier = [HumanMessage("Onde está meu pedido?"), AIMessage("Em trânsito."), HumanMessage("resuma nossa conversa")]

    assert fixed_answer(recall_state(*earlier)) is None


def test_saved_preferences_follow_the_new_conversation_reply():
    reply = nothing_earlier_reply("en", {"contact_channel": "whatsapp"}, [])

    assert reply.startswith("This conversation just started")
    assert reply.endswith("I have saved: contact channel whatsapp.")


def test_the_reply_is_in_the_screen_language():
    assert nothing_earlier_reply("es", {}, []).startswith("Esta conversación acaba de empezar")


def test_a_new_conversation_lists_the_topics_of_earlier_visits():
    topics = [
        {"topic": "delivery_time", "ref": None, "count": 3, "last": "2026-12-19"},
        {"topic": "order", "ref": "ORD-100006", "count": 1, "last": "2026-12-18"},
    ]

    reply = nothing_earlier_reply("pt-BR", {}, topics)

    assert reply == (
        "Nesta conversa ainda não falamos de nada. Nas suas visitas anteriores, você perguntou sobre: "
        "prazo de entrega (3 vezes, a última em 19/12) e o pedido ORD-100006 (18/12). Quer retomar algum deles?"
    )


def test_earlier_topics_read_in_english_with_the_month_name():
    topics = [{"topic": "returns", "ref": None, "count": 2, "last": "2026-12-19"}]

    assert "returns (2 times, last on Dec 19)" in nothing_earlier_reply("en", {}, topics)


def test_the_llm_is_told_to_summarize_the_conversation():
    rules = ANSWER_RULES.format(voice="", language="English")

    assert "summarize every topic of the earlier messages" in rules


def test_a_new_session_tells_the_llm_nothing_came_before():
    """Whatever the route, the model must not invent an earlier conversation (seen on the VPS, 19/12)."""
    from copilot.graph.nodes import NEW_CONVERSATION_NOTE, context_block

    customer = {"_id": "CUS-0003", "displayName": "Ethan Carter", "region": "US", "tier": "standard"}
    state = {"customer": customer, "route": Route.DIRECT, "messages": [HumanMessage("hm, before?")]}

    assert NEW_CONVERSATION_NOTE in context_block(state)
    earlier = [HumanMessage("Where is my order?"), AIMessage("In transit."), HumanMessage("and before?")]
    assert NEW_CONVERSATION_NOTE not in context_block({**state, "messages": earlier})


def test_the_llm_is_told_not_to_invent_earlier_messages():
    rules = ANSWER_RULES.format(voice="", language="English")

    assert "Never mention earlier messages that are not in the conversation" in rules


def test_the_vps_question_gets_the_fixed_reply_in_the_store_and_in_whatsapp():
    """«what we are talking before???» as Ethan typed it (19/12). The graph has no channel: both screens run this."""
    from copilot.tools.guardrails import route_by_rules

    text = "what we are talking before???"
    route, reason = route_by_rules(text)
    state = {**recall_state(HumanMessage(text), locale="en"), "route": route, "route_reason": reason}

    reply = fixed_answer(state)["reply"]

    assert reply.startswith("This conversation just started")
    assert "discussed" not in reply and "talked about" not in reply
