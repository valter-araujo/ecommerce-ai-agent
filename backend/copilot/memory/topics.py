"""Episodic memory: what the customer asked about, turn after turn, kept with their facts.

A topic is a label the code picks from the route and the words the router already knows,
never the customer's text. One document per customer (or visitor) holds the TOPICS_LIMIT
latest topics, each with how many times it came up and the day it last did, so the agent
can build on earlier visits and notice a question that keeps coming back.
"""

import re
from dataclasses import dataclass

from copilot.roles import Channel
from copilot.routes import Route
from copilot.tools.guardrails import ORDER_ID, PREFERENCE_REASON

RECENT_TOPICS = "recent_topics"  # the key of the topics document in the customer's namespace
TOPICS_LIMIT = 5

# Policy topics by the words of the question (en, pt-BR, es); the first match wins.
POLICY_TOPICS = (
    ("exchanges", re.compile(r"\b(exchanges?|trocas?|trocar|cambios?|cambiar)\b", re.I)),
    ("returns", re.compile(r"\b(returns?|refund|devolu\w*|reembols\w*)\b", re.I)),
    ("delivery_time", re.compile(r"\b(deliver\w*|shipping|entregas?|frete|envíos?|plazo)\b", re.I)),
    ("payment", re.compile(r"\b(pay\w*|pix|boleto|pag(ar|amento|o))\b", re.I)),
    ("care", re.compile(r"\b(wash|care|lavar|lavado|cuidados?)\b", re.I)),
    ("sizing", re.compile(r"\b(sizes?|sizing|tamanhos?|tallas?)\b", re.I)),
)
STORE_POLICY = "store_policy"


@dataclass(frozen=True)
class Topic:
    name: str  # order, a POLICY_TOPICS name, store_policy or preference
    ref: str | None = None  # the order number, when the question named one


def topic_of(route: str, route_reason: str, text: str) -> Topic | None:
    """The topic of one question, or None when the turn is not about the store (refusals, recalls, small talk)."""
    if route == Route.ORDERS:
        order = ORDER_ID.search(text)
        return Topic("order", order.group(0).upper() if order else None)
    if route == Route.RETRIEVE:
        return next((Topic(name) for name, cue in POLICY_TOPICS if cue.search(text)), Topic(STORE_POLICY))
    if route == Route.DIRECT and route_reason == PREFERENCE_REASON:
        return Topic("preference")
    return None


def with_topic(topics: list[dict], topic: Topic, day: str, channel: str) -> list[dict]:
    """The topics after one more question on `topic`: counted, moved first, the oldest dropped past the limit.
    `channel` is where it was asked last (copilot.roles.Channel)."""
    earlier = next((entry for entry in topics if same_topic(entry, topic)), None)
    count = earlier["count"] + 1 if earlier else 1
    noted = {"topic": topic.name, "ref": topic.ref, "count": count, "last": day, "channel": channel}
    others = [entry for entry in topics if entry is not earlier]
    return [noted, *others][:TOPICS_LIMIT]


def same_topic(entry: dict, topic: Topic) -> bool:
    return entry["topic"] == topic.name and entry.get("ref") == topic.ref


def context_line(topics: list[dict]) -> str:
    """How the LLM reads the topics, e.g. "returns (asked 3 times, last 2026-12-19); order ORD-100006 (asked 1 time,
    last 2026-12-18)". The count is spelled out: gpt-4o-mini read "sizing 1x" as the customer's size (19/12)."""
    return "; ".join(f"{label(entry)} ({asked(entry['count'])}, last {entry['last']}{via(entry)})" for entry in topics)


# How the LLM reads a channel: plain words it can repeat to the customer, never the code name.
CHANNEL_WORDS = {
    Channel.WEB: "the Mira chat in the store",
    Channel.WEBSITE: "the website",
    Channel.WHATSAPP_SIM: "WhatsApp",
    Channel.WHATSAPP: "WhatsApp",
    Channel.APP: "the app",
}


def channel_words(channel: str | None) -> str | None:
    """The channel in plain words, or None when it was not recorded (memory saved before 19/12)."""
    return CHANNEL_WORDS.get(channel or Channel.UNKNOWN)


def via(entry: dict) -> str:
    """ ", in WhatsApp"; nothing for topics saved before the channel was recorded."""
    words = channel_words(entry.get("channel"))
    return f", in {words}" if words else ""


def asked(count: int) -> str:
    return "asked 1 time" if count == 1 else f"asked {count} times"


def label(entry: dict) -> str:
    return f"{entry['topic']} {entry['ref']}" if entry.get("ref") else entry["topic"]
