"""Everything the graph delegates to the LLM, behind one small class.

The LLM does three things only: (1) write the answer from the context the
graph gives it, (2) propose candidate facts from the user's message, which
code then accepts or rejects, (3) break a routing tie. It never calls tools,
never chooses the customer and never writes to the database.
"""

from dataclasses import dataclass
from typing import Literal, Protocol

from langchain_core.messages import AnyMessage, SystemMessage
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field

from copilot.config import Settings
from copilot.memory.policy import ALLOWED
from copilot.replies import language_name
from copilot.roles import Role
from copilot.routes import Route

ANSWER_RULES = """You are the Retail Operations Copilot of MyOnlineRetail.
{voice}
Rules:
- Answer only from the CONTEXT below and the conversation. \
If the context does not cover the question, say you could not find it.
- Every sentence that uses a policy from the CONTEXT ends with its source number, like [1].
- Never invent order data, policies, dates or prices.
- Use the customer's saved preferences and what they said earlier in this conversation to personalize the answer \
when they matter to the question (for example their size, delivery option or contact channel). \
Never assume a preference that is not there, and never repeat the customer's contact details.
- If the CONTEXT has "Saved in this turn", confirm in one sentence that this preference is now saved.
- If the customer asks about this conversation (what was said before, a summary), summarize every topic of the \
earlier messages, in order, in at most 3 sentences. Never say you could not find it.
- If the CONTEXT lists "Earlier questions of the customer in this conversation", start with "Earlier" (in the \
customer's language) and say what each one was about (the product, size, order or policy), in order. \
When the CONTEXT gives where a question was asked ("on WhatsApp: ...", "no chat da Mira: ..."), always say it \
with that question, copying those channel words as written, e.g. "Earlier, on WhatsApp, you asked which coat \
size to order; then, in the Mira chat, where your order is". Never leave a given channel out. \
Never name a channel the CONTEXT does not give. Never say the conversation just started or that nothing came \
before, even if an earlier reply said so.
- Never mention earlier messages that are not in the conversation. If the CONTEXT says this is a new \
conversation, say there is nothing earlier in it yet.
- If "Earlier topics" lists the topic of this question 3 or more times, you may say once, briefly, \
that it came up before.
- You cannot change, cancel or delete anything. Say so if asked.
- Be brief: at most 4 sentences.
- Write the answer in the language of the customer's last message; if it is too short to tell, write in {language}. \
Never switch to the language of the CONTEXT."""

FACT_PROMPT = """Extract durable customer preferences stated by the user in this message. \
Ignore temporary states (today, this time, right now). Return an empty list if none.

MESSAGE: {message}"""

ROUTE_PROMPT = """Classify the support question. retrieve = store policies or product care; \
orders = the customer's own orders or deliveries; direct = anything else.

QUESTION: {question}"""


# The only thing the role changes: who the answer speaks to. Access rules do not depend on it.
VOICE = {
    Role.CUSTOMER: "You are talking with the customer named in the CONTEXT. Address them as you.",
    Role.AGENT: "You are helping a MyOnlineRetail support agent who is serving the customer named in the CONTEXT. "
    "Refer to the customer by first name, in the third person, and suggest the agent's next step when useful.",
}


class FactCandidate(BaseModel):
    type: str = Field(description="One of: " + ", ".join(ALLOWED))
    value: str = Field(description="The value exactly as the user stated it, lower case")
    confidence: float = Field(ge=0, le=1)


class FactCandidates(BaseModel):
    facts: list[FactCandidate] = Field(default_factory=list)


class RouteChoice(BaseModel):
    route: Literal[Route.LLM_CHOICES]


@dataclass(frozen=True)
class AnswerStyle:
    """How to answer, set by the server session: who is asking and in which language."""

    role: str
    locale: str | None = None


@dataclass
class LLMAnswer:
    text: str
    tokens: dict  # token usage reported by the provider, shown in the trace
    replayed: bool = False  # True when it came from the replay recording, not from the provider
    served_model: str | None = None  # the model the provider says answered (e.g. a dated version); None offline


@dataclass
class FactProposal:
    facts: list["FactCandidate"]
    tokens: dict  # token usage of the extraction call; empty in replay
    served_model: str | None = None


class LanguageModel(Protocol):
    """What the graph asks of a language model: the real one, the replay one (copilot.replay) or a test fake."""

    def answer(self, context_block: str, history: list[AnyMessage], style: AnswerStyle) -> LLMAnswer: ...

    def extract_facts(self, user_text: str) -> FactProposal: ...

    def classify_route(self, user_text: str) -> str: ...


def served_model(message) -> str | None:
    """The model name in the provider's response, not the one configured."""
    return (getattr(message, "response_metadata", None) or {}).get("model_name")


class CopilotLLM:
    def __init__(self, settings: Settings):
        if settings.openai_api_key is None:
            raise RuntimeError("OPENAI_API_KEY is missing in .env")
        self.chat = ChatOpenAI(
            model=settings.llm_model,
            temperature=0,
            timeout=30,
            max_retries=1,
            api_key=settings.openai_api_key.get_secret_value(),
        )

    def answer(self, context_block: str, history: list[AnyMessage], style: AnswerStyle) -> LLMAnswer:
        rules = ANSWER_RULES.format(voice=VOICE[style.role], language=language_name(style.locale))
        prompt = [SystemMessage(rules + "\n\nCONTEXT:\n" + context_block), *history]
        result = self.chat.invoke(prompt)
        return LLMAnswer(
            text=str(result.content), tokens=result.usage_metadata or {}, served_model=served_model(result)
        )

    def extract_facts(self, user_text: str) -> FactProposal:
        extractor = self.chat.with_structured_output(FactCandidates, include_raw=True)
        result = extractor.invoke(FACT_PROMPT.format(message=user_text))
        parsed = result["parsed"] or FactCandidates()
        raw = result["raw"]
        return FactProposal(facts=parsed.facts, tokens=raw.usage_metadata or {}, served_model=served_model(raw))

    def classify_route(self, user_text: str) -> str:
        chooser = self.chat.with_structured_output(RouteChoice)
        return chooser.invoke(ROUTE_PROMPT.format(question=user_text)).route
