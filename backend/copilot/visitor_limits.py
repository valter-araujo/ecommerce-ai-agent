"""Limits for the open store: anyone with the plain /loja link may browse, so cost is capped per IP and per day.

The store opens without an access code (the panel gets a plain link and QR Code). What costs money is
capped: meaning searches call the embedder, Mira calls the LLM. Per-IP windows stop one phone from
looping; daily budgets stop the whole internet. Over a daily budget the store still works: searches
fall back to words only ($search), Mira answers 429.
"""

import time
from collections import defaultdict, deque
from dataclasses import dataclass, field
from datetime import UTC, datetime

SESSIONS_PER_IP_PER_HOUR = 20  # a phone that reloads cannot reset its limits forever
SEARCHES_PER_IP_PER_MINUTE = 60
PURCHASES_PER_IP_PER_DAY = 10
MEANING_SEARCHES_PER_DAY = 3000  # each one may embed the query (OpenAI); repeats hit the cache
VISITOR_MESSAGES_PER_DAY = 600  # Mira turns of all code-less visitors together


@dataclass
class Window:
    """At most `limit` events per `seconds` for each key (an IP address)."""

    limit: int
    seconds: float
    events: dict[str, deque] = field(default_factory=lambda: defaultdict(deque))

    def allow(self, key: str, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        recent = self.events[key]
        while recent and now - recent[0] >= self.seconds:
            recent.popleft()
        if len(recent) >= self.limit:
            return False
        recent.append(now)
        return True


@dataclass
class DailyBudget:
    """At most `limit` uses per UTC day, for everyone together."""

    limit: int
    day: str = ""
    used: int = 0

    def spend(self, today: str | None = None) -> bool:
        today = today or datetime.now(UTC).date().isoformat()
        if today != self.day:
            self.day, self.used = today, 0
        if self.used >= self.limit:
            return False
        self.used += 1
        return True


@dataclass
class VisitorLimits:
    sessions: Window = field(default_factory=lambda: Window(SESSIONS_PER_IP_PER_HOUR, 3600))
    searches: Window = field(default_factory=lambda: Window(SEARCHES_PER_IP_PER_MINUTE, 60))
    purchases: Window = field(default_factory=lambda: Window(PURCHASES_PER_IP_PER_DAY, 86400))
    meaning_searches: DailyBudget = field(default_factory=lambda: DailyBudget(MEANING_SEARCHES_PER_DAY))
    messages: DailyBudget = field(default_factory=lambda: DailyBudget(VISITOR_MESSAGES_PER_DAY))


def client_ip(forwarded_for: str | None, peer: str | None) -> str:
    """The visitor's address: Caddy sets X-Forwarded-For to the real client (it trusts no proxy before it)."""
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    return peer or "unknown"
