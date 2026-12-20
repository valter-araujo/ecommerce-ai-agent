"""A question about the conversation: a fixed reply when there is nothing earlier, the LLM otherwise."""

import pytest
from langchain_core.messages import AIMessage, HumanMessage

from copilot.agent import Agent
from copilot.config import Settings
from copilot.graph.nodes import (
    EARLIER_QUESTIONS_NOTE,
    NEW_CONVERSATION_NOTE,
    context_block,
    earlier_questions,
    fixed_answer,
    history_for_answer,
    nothing_earlier_reply,
)
from copilot.llm import ANSWER_RULES
from copilot.roles import Channel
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
        "Nesta conversa ainda não falamos de nada. Antes, você perguntou sobre: "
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


ETHAN = {"_id": "CUS-0003", "displayName": "Ethan Carter", "region": "US", "tier": "standard"}

# Valter's test on the VPS (19/12 20:23 BRT): a recall question, a size question in the store,
# then «what we are talking before???» in the simulated WhatsApp, the same session.
SESSIONS_BY_LOCALE = {
    "en": ("what we are talking before???", "Which coat size should I order?"),
    "pt-BR": ("sobre o que falamos anteriormente?", "Qual tamanho de casaco devo pedir?"),
    "es": ("¿de qué hablábamos antes?", "¿Qué talla de abrigo debo pedir?"),
}


def recall_after_a_question(locale: str) -> dict:
    recall, question = SESSIONS_BY_LOCALE[locale]
    messages = [
        HumanMessage(recall),
        AIMessage(nothing_earlier_reply(locale, {}, [])),
        HumanMessage(question),
        AIMessage("..."),
        HumanMessage(recall),
    ]
    return {**recall_state(*messages, locale=locale), "customer": ETHAN}


@pytest.mark.parametrize("locale", list(SESSIONS_BY_LOCALE))
def test_after_a_question_the_recall_names_it_and_not_the_empty_conversation(locale):
    state = recall_after_a_question(locale)
    question = SESSIONS_BY_LOCALE[locale][1]

    assert fixed_answer(state) is None  # the LLM writes it, from the question below
    assert earlier_questions(state) == [question]
    block = context_block(state)
    assert f"{EARLIER_QUESTIONS_NOTE}«{question}»" in block
    assert NEW_CONVERSATION_NOTE not in block


@pytest.mark.parametrize("locale", list(SESSIONS_BY_LOCALE))
def test_the_llm_does_not_read_the_earlier_recall_and_its_empty_reply(locale):
    """With the old «nothing earlier yet» in the history, gpt-4o-mini copied it 6 times in 9 (Mac, 19/12)."""
    state = recall_after_a_question(locale)
    recall, question = SESSIONS_BY_LOCALE[locale]

    history = history_for_answer(state)

    assert [message.content for message in history] == [question, "...", recall]


def test_other_routes_read_the_whole_conversation():
    state = {**recall_after_a_question("en"), "route": Route.RETRIEVE, "route_reason": "policy_keywords"}

    assert history_for_answer(state) == state["messages"]


@pytest.mark.parametrize("locale", list(SESSIONS_BY_LOCALE))
def test_asking_twice_about_an_empty_conversation_still_gets_the_fixed_reply(locale):
    recall = SESSIONS_BY_LOCALE[locale][0]
    state = recall_state(
        HumanMessage(recall), AIMessage(nothing_earlier_reply(locale, {}, [])), HumanMessage(recall), locale=locale
    )

    assert fixed_answer(state)["trace"][-1]["detail"] == {"reason": "no_earlier_messages"}


def test_other_routes_do_not_list_the_earlier_questions():
    state = {**recall_after_a_question("en"), "route": Route.RETRIEVE, "route_reason": "policy_keywords"}

    assert EARLIER_QUESTIONS_NOTE not in context_block(state)


def test_the_llm_is_told_to_name_the_earlier_questions_even_after_an_empty_reply():
    rules = ANSWER_RULES.format(voice="", language="English")

    assert "Never say the conversation just started" in rules
    assert "even if an earlier reply said so" in rules


class RecordingGraph:
    """The compiled graph as Agent.ask sees it: records each turn's config, answers like the recall route."""

    def __init__(self):
        self.configs, self.inputs = [], []

    def invoke(self, graph_input, config):
        self.configs.append(config["configurable"])
        self.inputs.append(graph_input)
        return {"reply": "", "route": Route.DIRECT, "role": "customer", "route_reason": RECALL_REASON, "trace": []}


@pytest.mark.parametrize("first, then", [(Channel.WEB, Channel.WHATSAPP_SIM), (Channel.WHATSAPP_SIM, Channel.WEB)])
def test_the_store_and_the_simulated_whatsapp_share_one_conversation_and_one_memory(first, then):
    """Changing the channel changes nothing the agent remembers: same thread, same long-term namespace.
    The channel itself goes along, so each fact and topic says where it was said."""
    agent = Agent.__new__(Agent)
    agent.graph = RecordingGraph()
    agent.settings = Settings(_env_file=None)
    agent.save_trace = lambda _turn, _outcome: type("Saved", (), {"step": {}, "trace_id": "t", "cost_usd": 0.0})()

    for channel in (first, then):
        agent.ask(
            "CUS-0003", "session-1", "what we are talking before???", "en", visitor_id="visitor-1", channel=channel
        )

    first_turn, then_turn = agent.graph.configs
    assert {**first_turn, "channel": then} == then_turn  # only the channel changes, and it is recorded


@pytest.mark.parametrize(
    "first, then, words",
    [
        (Channel.WEB, Channel.WHATSAPP_SIM, "in the Mira chat"),
        (Channel.WHATSAPP_SIM, Channel.WEB, "on WhatsApp"),
    ],
)
def test_the_recall_tells_the_llm_where_each_earlier_question_was_asked(first, then, words):
    """Valter, 20/12: «falar o canal sempre», e «antes»."""
    question = HumanMessage("Which coat size should I order?", additional_kwargs={"channel": first})
    recall = HumanMessage("what we are talking before???", additional_kwargs={"channel": then})
    state = {**recall_state(question, AIMessage("..."), recall, locale="en"), "customer": ETHAN, "channel": then}

    assert f"{words}: «Which coat size should I order?»" in context_block(state)


@pytest.mark.parametrize(
    "locale, words", [("pt-BR", "no chat da Mira"), ("es", "en el chat de Mira"), ("en", "in the Mira chat")]
)
def test_the_channel_of_an_earlier_question_is_written_in_the_screen_language(locale, words):
    question = HumanMessage("Qual tamanho?", additional_kwargs={"channel": Channel.WEB})
    recall = HumanMessage("sobre o que falamos antes?", additional_kwargs={"channel": Channel.WHATSAPP_SIM})
    state = {**recall_state(question, AIMessage("..."), recall, locale=locale), "customer": ETHAN}

    assert f"{words}: «Qual tamanho?»" in context_block(state)


def test_questions_saved_before_the_channel_was_recorded_name_no_channel():
    state = recall_after_a_question("en")

    assert f"{EARLIER_QUESTIONS_NOTE}«Which coat size should I order?»\n" in context_block(state) + "\n"


def test_the_llm_is_told_to_say_earlier_and_the_channel():
    rules = ANSWER_RULES.format(voice="", language="English")

    assert 'start with "Earlier"' in rules
    assert "Never name a channel the CONTEXT does not give" in rules


def test_each_question_keeps_its_channel_in_the_conversation():
    agent = Agent.__new__(Agent)
    agent.graph = RecordingGraph()
    agent.settings = Settings(_env_file=None)
    agent.save_trace = lambda _turn, _outcome: type("Saved", (), {"step": {}, "trace_id": "t", "cost_usd": 0.0})()

    agent.ask("CUS-0003", "s1", "Which coat size should I order?", "en", channel=Channel.WHATSAPP_SIM)

    assert agent.graph.inputs[-1]["messages"][0].additional_kwargs == {"channel": "whatsapp_sim"}
