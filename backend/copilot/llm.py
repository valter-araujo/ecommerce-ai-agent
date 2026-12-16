"""Everything the graph delegates to the LLM, behind one small class.

The LLM does three things only: (1) write the answer from the context the
graph gives it, (2) propose candidate facts from the user's message, which
code then accepts or rejects, (3) break a routing tie. It never calls tools,
never chooses the customer and never writes to the database.
"""

from typing import Literal

from langchain_core.messages import AnyMessage, SystemMessage
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field

from copilot.config import Settings

ANSWER_RULES = """You are the Retail Operations Copilot of MyOnlineRetail, helping support agents.
Rules:
- Answer only from the CONTEXT below and the conversation. If the context does not cover the question, say you could not find it.
- Cite policy sources as [n] using the numbers of the context items.
- Never invent order data, policies, dates or prices.
- You cannot change, cancel or delete anything. Say so if asked.
- Be brief: at most 4 sentences."""


class FactCandidate(BaseModel):
    type: str = Field(description="One of: contact_channel, preferred_language, clothing_size, shoe_size, delivery_preference")
    value: str = Field(description="The value exactly as the user stated it, lower case")
    confidence: float = Field(ge=0, le=1)


class FactCandidates(BaseModel):
    facts: list[FactCandidate] = Field(default_factory=list)


class RouteChoice(BaseModel):
    route: Literal["retrieve", "orders", "direct"]


class CopilotLLM:
    def __init__(self, settings: Settings):
        if settings.openai_api_key is None:
            raise RuntimeError("OPENAI_API_KEY is missing in .env")
        self.chat = ChatOpenAI(model=settings.llm_model, temperature=0, timeout=30, max_retries=1,
                               api_key=settings.openai_api_key.get_secret_value())
        self.usage: dict = {}

    def answer(self, context_block: str, history: list[AnyMessage]) -> str:
        prompt = [SystemMessage(ANSWER_RULES + "\n\nCONTEXT:\n" + context_block), *history]
        result = self.chat.invoke(prompt)
        self.usage = result.usage_metadata or {}
        return str(result.content)

    def extract_facts(self, user_text: str) -> list[FactCandidate]:
        extractor = self.chat.with_structured_output(FactCandidates)
        result = extractor.invoke(
            "Extract durable customer preferences stated by the user in this message. "
            "Ignore temporary states (today, this time, right now). Return an empty list if none.\n\n"
            f"MESSAGE: {user_text}"
        )
        return result.facts

    def classify_route(self, user_text: str) -> str:
        chooser = self.chat.with_structured_output(RouteChoice)
        result = chooser.invoke(
            "Classify the support question. retrieve = store policies or product care; "
            "orders = the customer's own orders or deliveries; direct = anything else.\n\n"
            f"QUESTION: {user_text}"
        )
        return result.route
