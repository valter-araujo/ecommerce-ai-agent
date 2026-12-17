"""Test doubles: an offline LLM and a keyword-hashing embedder.

They let the whole graph run against a local Atlas without any provider.
The hashing embedder is NOT semantic: it only measures shared words.
"""

import hashlib
import math
import re

from copilot.llm import FactCandidate, FactProposal, LLMAnswer
from copilot.routes import Route

WORD = re.compile(r"[a-z]+")
STOP = {"the", "a", "an", "i", "my", "in", "of", "to", "and", "is", "be", "can", "it", "for", "or", "on", "by", "are"}


def hashing_embed(text: str, dims: int = 1536) -> list[float]:
    vector = [0.0] * dims
    for word in WORD.findall(text.lower()):
        if word in STOP:
            continue
        stem = word[:5]  # crude stemming: "returned" and "return" share a slot
        vector[int(hashlib.md5(stem.encode()).hexdigest(), 16) % dims] += 1.0
    norm = math.sqrt(sum(v * v for v in vector)) or 1.0
    return [v / norm for v in vector]


class FakeLLM:
    """Deterministic stand-in for CopilotLLM."""

    NO_TOKENS = {"input_tokens": 0, "output_tokens": 0}

    def answer(self, context_block: str, history, style=None) -> LLMAnswer:
        return LLMAnswer(text=self.reply_text(context_block, history), tokens=self.NO_TOKENS)

    def reply_text(self, context_block: str, history) -> str:
        text = history[-1].content.lower()
        if "before" in text:  # recall the conversation
            return "Earlier you said: " + " | ".join(m.content for m in history[:-1] if m.type == "human")
        if "contact" in text and "contact_channel=" in context_block:
            channel = context_block.split("contact_channel=")[1].split(",")[0].split("\n")[0]
            return f"Your saved preference is {channel.capitalize()}."
        return "Based on the context [1]: " + context_block.splitlines()[-1][:120]

    def extract_facts(self, user_text: str) -> FactProposal:
        found = []
        for channel in ("whatsapp", "email", "chat", "phone"):
            if channel in user_text.lower():
                found.append(FactCandidate(type="contact_channel", value=channel, confidence=0.9))
        for email in re.findall(r"[\w.+-]+@[\w-]+\.[\w.]+", user_text):
            found.append(FactCandidate(type="contact_email", value=email, confidence=0.9))
        return FactProposal(facts=found, tokens=self.NO_TOKENS)

    def classify_route(self, user_text: str) -> str:
        return Route.DIRECT
