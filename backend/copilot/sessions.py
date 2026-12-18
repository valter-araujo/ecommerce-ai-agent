"""Server-side state of one conversation: the role, the customer and the purchase limit.

Shared by the web screen and the WhatsApp channel. Messages and recordings have no per-session
limit (Valter, Dec 17); the daily spend cap in copilot/spend.py protects the LLM budget instead.
"""

from dataclasses import dataclass

from copilot.roles import PURCHASES_PER_SESSION, Channel

MAX_MESSAGE_CHARS = 500  # one question, on the screen and on WhatsApp


@dataclass
class Session:
    """One visitor, the projector or one WhatsApp sender. Lives in memory (one process)."""

    role: str
    customer_id: str
    channel: str = Channel.WEB
    # Whose long-term facts: one visitor's own; None for the projector, which keeps the customer's.
    visitor_id: str | None = None
    purchases: int = 0
    viewed_offer: bool = False  # product_viewed is recorded once per session

    def purchases_left(self) -> int:
        return PURCHASES_PER_SESSION[self.role] - self.purchases
