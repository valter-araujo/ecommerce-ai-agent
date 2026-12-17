"""Server-side state of one conversation: the role, the customer and the message limits.

Shared by the web screen and the WhatsApp channel, so both keep the same limits.
"""

from dataclasses import dataclass, field

from copilot.roles import (
    MESSAGES_PER_MINUTE,
    MESSAGES_PER_SESSION,
    PURCHASES_PER_SESSION,
    TRANSCRIPTIONS_PER_MINUTE,
    TRANSCRIPTIONS_PER_SESSION,
)

SECONDS_PER_MINUTE = 60
MAX_MESSAGE_CHARS = 500  # one question, on the screen and on WhatsApp


@dataclass
class Session:
    """One visitor, the projector or one WhatsApp sender. Lives in memory (one process)."""

    role: str
    customer_id: str
    channel: str = "web"
    sent: list[float] = field(default_factory=list)  # monotonic time of each message
    transcribed: list[float] = field(default_factory=list)  # monotonic time of each voice recording
    purchases: int = 0
    viewed_offer: bool = False  # product_viewed is recorded once per session
    open_store: bool = False  # came in by the plain /loja link, with no access code: visitor limits apply

    def purchases_left(self) -> int:
        return PURCHASES_PER_SESSION[self.role] - self.purchases

    def messages_left(self) -> int:
        return MESSAGES_PER_SESSION[self.role] - len(self.sent)

    def over_minute_limit(self, now: float) -> bool:
        return count_last_minute(self.sent, now) >= MESSAGES_PER_MINUTE[self.role]

    def may_send(self, now: float) -> bool:
        return self.messages_left() > 0 and not self.over_minute_limit(now)

    def transcriptions_left(self) -> int:
        return TRANSCRIPTIONS_PER_SESSION[self.role] - len(self.transcribed)

    def over_transcription_minute_limit(self, now: float) -> bool:
        return count_last_minute(self.transcribed, now) >= TRANSCRIPTIONS_PER_MINUTE[self.role]


def count_last_minute(times: list[float], now: float) -> int:
    return sum(1 for moment in times if now - moment < SECONDS_PER_MINUTE)
