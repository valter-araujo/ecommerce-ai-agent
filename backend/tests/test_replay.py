"""LLM replay: what a rehearsal records is played back without the provider."""

from langchain_core.messages import AIMessage, HumanMessage

from copilot.config import Settings
from copilot.llm import AnswerStyle
from copilot.replay import (
    LLMMode,
    Recording,
    RecordingLLM,
    ReplayLLM,
    build_providers,
    recording_embedder,
    replay_embedder,
)
from copilot.replies import fixed_reply
from copilot.roles import Role
from copilot.routes import Route
from tests.fakes import FakeLLM, hashing_embed

STYLE = AnswerStyle(role=Role.CUSTOMER, locale="pt-BR")
CONTEXT = "Customer: Ari Brightwater, region: EU, tier: gold\n[1] returns-eu - Outerwear: 60 days."
HISTORY = [HumanMessage("Hi"), AIMessage("Hello!"), HumanMessage("Can I return a coat after 40 days?")]


def recorder(tmp_path) -> RecordingLLM:
    return RecordingLLM(FakeLLM(), Recording(tmp_path / "replay.json"))


def player(tmp_path) -> ReplayLLM:
    """A new Recording read from disk, as the API reads it when it starts in replay mode."""
    return ReplayLLM(Recording(tmp_path / "replay.json"))


def test_recorded_answer_is_played_back_from_the_file(tmp_path):
    live = recorder(tmp_path).answer(CONTEXT, HISTORY, STYLE)
    replayed = player(tmp_path).answer(CONTEXT, HISTORY, STYLE)
    assert replayed.text == live.text
    assert replayed.tokens == live.tokens
    assert replayed.replayed and not live.replayed


def test_same_question_with_another_context_uses_the_answer_by_question(tmp_path):
    live = recorder(tmp_path).answer(CONTEXT, HISTORY, STYLE)
    other_turn = [HumanMessage("  can I RETURN a coat after 40 days? ")]
    replayed = player(tmp_path).answer(CONTEXT + "\nSaved preferences: contact_channel=email", other_turn, STYLE)
    assert replayed.text == live.text


def test_answer_by_question_keeps_language_and_role_apart(tmp_path):
    recorder(tmp_path).answer(CONTEXT, HISTORY, STYLE)
    in_english = AnswerStyle(role=Role.CUSTOMER, locale="en")
    replayed = player(tmp_path).answer(CONTEXT, [HISTORY[-1]], in_english)
    assert replayed.text == fixed_reply("en", "not_recorded")


def test_unrecorded_question_gets_a_fixed_reply_and_a_safe_route(tmp_path):
    replay = player(tmp_path)
    question = [HumanMessage("Do you sell bicycles on Mars?")]
    assert replay.answer(CONTEXT, question, STYLE).text == fixed_reply("pt-BR", "not_recorded")
    assert replay.classify_route("Do you sell bicycles on Mars?") == Route.DIRECT
    assert replay.extract_facts("Do you sell bicycles on Mars?").facts == []


def test_facts_and_route_are_played_back(tmp_path):
    live = recorder(tmp_path)
    facts = live.extract_facts("Please use WhatsApp to reach me").facts
    route = live.classify_route("Please use WhatsApp to reach me")
    replay = player(tmp_path)
    assert replay.extract_facts("please use whatsapp to reach me").facts == facts
    assert facts and replay.classify_route("Please use WhatsApp to reach me") == route


def test_question_vector_is_played_back_and_unrecorded_one_finds_nothing(tmp_path):
    recording = Recording(tmp_path / "replay.json")
    vector = recording_embedder(hashing_embed, recording)("Can I return a coat?")
    embed = replay_embedder(Recording(tmp_path / "replay.json"), dimensions=1536)
    assert embed("can i return a coat?") == vector
    unrecorded = embed("Where is Atlantis?")
    assert len(unrecorded) == 1536 and sum(unrecorded) == 1.0


def test_replay_mode_needs_no_api_key(tmp_path):
    settings = Settings(llm_mode=LLMMode.REPLAY, replay_path=tmp_path / "replay.json", _env_file=None)
    assert settings.openai_api_key is None
    llm, _ = build_providers(settings)
    assert isinstance(llm, ReplayLLM)


def test_file_is_complete_after_each_call(tmp_path):
    recorder(tmp_path).answer(CONTEXT, HISTORY, STYLE)
    assert not (tmp_path / "replay.partial").exists()
    assert Recording(tmp_path / "replay.json").count("answer") == 1
