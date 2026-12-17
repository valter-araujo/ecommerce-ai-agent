"""Daily spend cap for the public side of the demo (PUB-03).

Visitors (phones, store assistant, WhatsApp) have no message or recording limit. One safety net
stays: an estimate of what their LLM and voice calls cost today. Past the cap, their questions are
refused until the next day, so a leaked QR Code cannot turn into a large OpenAI bill. The support
agent on the projector is never paused: the demo on stage keeps going.
"""

import logging
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from pymongo.collection import Collection
from pymongo.errors import PyMongoError

from copilot.roles import Role

log = logging.getLogger("copilot.spend")

# The demo day follows Brasília time: the counter starts over at midnight BRT.
DEMO_TIMEZONE = ZoneInfo("America/Sao_Paulo")
# Detail of the 429 the screen turns into "paused for today".
PAUSED_DETAIL = "daily_budget"
# A recording is charged as if it used the whole 30 s the screen allows: an upper bound.
RECORDING_MINUTES = 0.5


class DailySpend:
    """Estimated US dollars spent today by visitors. In memory, seeded from agent_traces at startup."""

    def __init__(self, cap_usd: float, now=lambda: datetime.now(DEMO_TIMEZONE)):
        self.cap_usd = cap_usd
        self.now = now
        self.day = now().date()
        self.spent_usd = 0.0

    def counts(self, role: str) -> bool:
        return role != Role.AGENT

    def paused(self, role: str) -> bool:
        self.start_new_day_if_needed()
        return self.counts(role) and self.spent_usd >= self.cap_usd

    def add(self, role: str, usd: float) -> None:
        self.start_new_day_if_needed()
        if self.counts(role):
            self.spent_usd += usd

    def start_new_day_if_needed(self) -> None:
        today = self.now().date()
        if today != self.day:
            self.day, self.spent_usd = today, 0.0

    def load_today(self, traces: Collection) -> None:
        """What visitors already spent today, from the cost each trace records. A restart keeps the cap."""
        midnight = datetime.combine(self.day, time.min, DEMO_TIMEZONE)
        pipeline = [
            {"$match": {"at": {"$gte": midnight, "$lt": midnight + timedelta(days=1)}, "role": {"$ne": Role.AGENT}}},
            {"$group": {"_id": None, "usd": {"$sum": "$llm.costUsd"}}},
        ]
        try:
            totals = list(traces.aggregate(pipeline))
        except PyMongoError as error:
            log.warning("daily spend starts at zero: %s", type(error).__name__)
            return
        self.spent_usd = totals[0]["usd"] if totals else 0.0


def recording_cost_usd(usd_per_minute: float) -> float:
    return usd_per_minute * RECORDING_MINUTES
