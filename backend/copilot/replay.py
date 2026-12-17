"""LLM replay: record the provider's answers in a rehearsal, play them back when the network or the LLM fails.

Three modes, set by LLM_MODE in .env:
  live    call OpenAI (default).
  record  call OpenAI and save every result in the recording file (backend/data/replay.json).
  replay  never call OpenAI: answers, routes, facts and question vectors come from the recording.

Atlas is still used in replay mode: vector search, orders and memory run for real, only the
provider is replaced. A question that was not recorded never reaches a guess: the answer is a
fixed reply that says so, and its vector finds no source above the score floor.
"""

import hashlib
import json
import logging
import threading
from pathlib import Path
from typing import Callable

from langchain_core.messages import AnyMessage

from copilot.config import Settings
from copilot.embeddings import embed_texts
from copilot.llm import AnswerStyle, CopilotLLM, FactCandidate, FactProposal, LanguageModel, LLMAnswer
from copilot.replies import fixed_reply
from copilot.routes import Route

log = logging.getLogger("copilot.replay")

Embedder = Callable[[str], list[float]]


class LLMMode:
    LIVE = "live"
    RECORD = "record"
    REPLAY = "replay"
    ALL = (LIVE, RECORD, REPLAY)


class Section:
    """One part of the recording file per kind of provider call."""

    ANSWER = "answer"  # exact turn: role, language, context and conversation
    ANSWER_BY_QUESTION = "answer_by_question"  # same question, when the exact turn differs
    FACTS = "facts"
    ROUTE = "route"
    EMBEDDING = "embedding"
    ALL = (ANSWER, ANSWER_BY_QUESTION, FACTS, ROUTE, EMBEDDING)


def normalized(text: str) -> str:
    """Case and spacing do not make a different question."""
    return " ".join(text.lower().split())


def key_of(*parts) -> str:
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


class Recording:
    """The recording file: {section: {key: {"question": text, "value": result}}}, saved after each write."""

    def __init__(self, path: Path):
        self.path = path
        stored = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        self.sections = {section: stored.get(section, {}) for section in Section.ALL}
        self.lock = threading.Lock()  # the API answers requests in parallel threads

    def get(self, section: str, key: str):
        entry = self.sections[section].get(key)
        return None if entry is None else entry["value"]

    def put(self, section: str, key: str, question: str, value) -> None:
        with self.lock:
            self.sections[section][key] = {"question": question, "value": value}
            self.save()

    def count(self, section: str) -> int:
        return len(self.sections[section])

    def save(self) -> None:
        # Write a sibling file, then rename: a crash never leaves half a recording.
        partial = self.path.with_suffix(".partial")
        partial.write_text(json.dumps(self.sections, ensure_ascii=False, indent=1, sort_keys=True) + "\n")
        partial.replace(self.path)


def answer_keys(context_block: str, history: list[AnyMessage], style: AnswerStyle) -> tuple[str, str, str]:
    """(exact key, by-question key, question). The question is the latest human message."""
    question = next((message.content for message in reversed(history) if message.type == "human"), "")
    conversation = [(message.type, message.content) for message in history]
    exact = key_of(style.role, style.locale, context_block, conversation)
    by_question = key_of(style.role, style.locale, normalized(question))
    return exact, by_question, question


class RecordingLLM:
    """Calls the real LLM and keeps a copy of every result."""

    def __init__(self, llm: LanguageModel, recording: Recording):
        self.llm = llm
        self.recording = recording

    def answer(self, context_block: str, history: list[AnyMessage], style: AnswerStyle) -> LLMAnswer:
        result = self.llm.answer(context_block, history, style)
        exact, by_question, question = answer_keys(context_block, history, style)
        value = {"text": result.text, "tokens": result.tokens}
        self.recording.put(Section.ANSWER, exact, question, value)
        self.recording.put(Section.ANSWER_BY_QUESTION, by_question, question, value)
        return result

    def extract_facts(self, user_text: str) -> FactProposal:
        proposal = self.llm.extract_facts(user_text)
        value = [fact.model_dump() for fact in proposal.facts]
        self.recording.put(Section.FACTS, key_of(normalized(user_text)), user_text, value)
        return proposal

    def classify_route(self, user_text: str) -> str:
        route = self.llm.classify_route(user_text)
        self.recording.put(Section.ROUTE, key_of(normalized(user_text)), user_text, route)
        return route


class ReplayLLM:
    """Answers from the recording only; it holds no provider client and no API key."""

    def __init__(self, recording: Recording):
        self.recording = recording

    def answer(self, context_block: str, history: list[AnyMessage], style: AnswerStyle) -> LLMAnswer:
        exact, by_question, question = answer_keys(context_block, history, style)
        recorded = self.recording.get(Section.ANSWER, exact) or self.recording.get(
            Section.ANSWER_BY_QUESTION, by_question
        )
        if recorded is None:
            log.warning("replay: no recorded answer for %r", question[:80])
            return LLMAnswer(text=fixed_reply(style.locale, "not_recorded"), tokens={}, replayed=True)
        return LLMAnswer(text=recorded["text"], tokens=recorded["tokens"], replayed=True)

    def extract_facts(self, user_text: str) -> FactProposal:
        recorded = self.recording.get(Section.FACTS, key_of(normalized(user_text))) or []
        return FactProposal(facts=[FactCandidate(**fact) for fact in recorded], tokens={})

    def classify_route(self, user_text: str) -> str:
        # Not recorded: the safe route, which ends in the "not recorded" answer.
        return self.recording.get(Section.ROUTE, key_of(normalized(user_text))) or Route.DIRECT


def recording_embedder(embed: Embedder, recording: Recording) -> Embedder:
    def embed_and_record(text: str) -> list[float]:
        vector = embed(text)
        recording.put(Section.EMBEDDING, key_of(normalized(text)), text, vector)
        return vector

    return embed_and_record


def replay_embedder(recording: Recording, dimensions: int) -> Embedder:
    # One fixed axis: real embeddings are spread over all dimensions, so it scores
    # near 0.5 against every source, below the floor, and retrieval finds nothing.
    unrecorded = [1.0] + [0.0] * (dimensions - 1)

    def embed_from_recording(text: str) -> list[float]:
        vector = recording.get(Section.EMBEDDING, key_of(normalized(text)))
        if vector is None:
            log.warning("replay: no recorded vector for %r", text[:80])
            return unrecorded
        return vector

    return embed_from_recording


def build_providers(settings: Settings) -> tuple[LanguageModel, Embedder]:
    """The LLM and the question embedder for the configured mode."""
    if settings.llm_mode == LLMMode.REPLAY:
        recording = Recording(settings.replay_path)
        return ReplayLLM(recording), replay_embedder(recording, settings.embedding_dimensions)
    llm = CopilotLLM(settings)

    def embed(text: str) -> list[float]:
        return embed_texts(settings, [text])[0]

    if settings.llm_mode == LLMMode.RECORD:
        recording = Recording(settings.replay_path)
        return RecordingLLM(llm, recording), recording_embedder(embed, recording)
    return llm, embed
