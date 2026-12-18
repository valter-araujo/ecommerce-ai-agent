"""WhatsApp channel through the Meta Cloud API (DIF-07). Same agent, same guardrails, customer mode only.

Meta first checks the webhook with a GET (hub.verify_token must match ours, hub.challenge goes back).
Then it POSTs JSON for each event. The API checks X-Hub-Signature-256 (HMAC-SHA256 of the raw body,
keyed with the App Secret), drops repeats (Meta retries for up to 7 days and may send duplicates),
answers 200 at once and runs the turn in the background. The reply goes back through the Graph API,
at most one message every 6 s to the same person (Meta's pair rate, error 131056).

The phone number is never stored: the session key is an HMAC of the WhatsApp id, keyed with the
App Secret. The number's calling code picks the answer language and the demo customer.
Read on developers.facebook.com, Dec 18, 2026: webhooks/create-webhook-endpoint, webhooks/overview,
messages/text-messages, about-the-platform.
"""

import hashlib
import hmac
import logging
import re
import threading
import time
from collections import OrderedDict
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass

from copilot.replies import fixed_reply
from copilot.roles import Channel, Role
from copilot.sessions import MAX_MESSAGE_CHARS, Session
from copilot.spend import DailySpend

log = logging.getLogger("copilot.whatsapp")

WEBHOOK_PATH = "/api/whatsapp/webhook"
CHANNEL = Channel.WHATSAPP
SIGNATURE_PREFIX = "sha256="
SUBSCRIBE_MODE = "subscribe"
SECONDS_BETWEEN_SENDS_TO_ONE_USER = 6.0  # Meta: 1 message every 6 s to the same WhatsApp user
MAX_REPLY_CHARS = 1500  # Meta accepts 4,096; a longer answer is hard to read on a phone
SEEN_MESSAGES_KEPT = 1000
SESSION_KEY_HEX_CHARS = 24
# Calling code of the sender -> (answer language, country of the demo customer). Longest code wins.
CALLING_CODES = {
    "55": ("pt-BR", "BR"),
    "351": ("pt-BR", None),
    "52": ("es", "MX"),
    "34": ("es", "ES"),
    "54": ("es", None),
    "56": ("es", None),
    "57": ("es", None),
    "51": ("es", None),
    "1": ("en", "US"),
    "65": ("en", "SG"),
}
DEFAULT_PROFILE = ("en", None)
MARKDOWN_BOLD = re.compile(r"\*\*(.+?)\*\*")
MARKDOWN_HEADING = re.compile(r"^#+\s*", re.MULTILINE)


@dataclass(frozen=True)
class InboundMessage:
    message_id: str  # "wamid...."
    wa_id: str  # WhatsApp id, normally the number without "+": only used to reply, never stored
    text: str  # empty for audio, image and every other type that is not text

    @classmethod
    def all_in(cls, payload: Mapping) -> list["InboundMessage"]:
        """Messages from people in one webhook POST. Delivery statuses (sent, read) are left out."""
        return [cls.from_event(event) for event in message_events(payload)]

    @classmethod
    def from_event(cls, event: Mapping) -> "InboundMessage":
        text = event.get("text", {}).get("body", "") if event.get("type") == "text" else ""
        return cls(message_id=event.get("id", ""), wa_id=event.get("from", ""), text=text.strip())


def message_events(payload: Mapping) -> Iterator[Mapping]:
    """value.messages[] of every change of field "messages": a POST can carry a batch."""
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            if change.get("field") == "messages":
                yield from change.get("value", {}).get("messages", [])


def is_signed(app_secret: str, body: bytes, signature: str | None) -> bool:
    """X-Hub-Signature-256 is "sha256=" + HMAC-SHA256 of the raw body with the App Secret."""
    if not signature or not signature.startswith(SIGNATURE_PREFIX):
        return False
    expected = hmac.new(app_secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature.removeprefix(SIGNATURE_PREFIX))


def caller_profile(wa_id: str) -> tuple[str, str | None]:
    """(locale, demo country) from the number's calling code."""
    for code in sorted(CALLING_CODES, key=len, reverse=True):
        if wa_id.startswith(code):
            return CALLING_CODES[code]
    return DEFAULT_PROFILE


def plain_text(reply: str) -> str:
    """The agent's answer as WhatsApp text: *bold*, no headings, short enough for a phone."""
    text = MARKDOWN_HEADING.sub("", MARKDOWN_BOLD.sub(r"*\1*", reply)).strip()
    if len(text) <= MAX_REPLY_CHARS:
        return text
    return text[: MAX_REPLY_CHARS - 1].rstrip() + "…"


class SeenMessages:
    """Message ids already accepted, so a Meta retry is not answered twice. Bounded."""

    def __init__(self, kept: int = SEEN_MESSAGES_KEPT):
        self.kept = kept
        self.ids: OrderedDict[str, None] = OrderedDict()
        self.lock = threading.Lock()

    def first_time(self, message_id: str) -> bool:
        with self.lock:
            if message_id in self.ids:
                return False
            self.ids[message_id] = None
            if len(self.ids) > self.kept:
                self.ids.popitem(last=False)
            return True


class GraphMessages:
    """Sends a text message through the Graph API: POST /<version>/<phone number id>/messages."""

    def __init__(self, http, phone_number_id: str, access_token: str, graph_version: str):
        self.http = http  # httpx.Client
        self.url = f"https://graph.facebook.com/{graph_version}/{phone_number_id}/messages"
        self.headers = {"Authorization": f"Bearer {access_token}"}

    def create(self, to: str, body: str) -> None:
        message = {"messaging_product": "whatsapp", "recipient_type": "individual", "to": to, "type": "text"}
        response = self.http.post(self.url, headers=self.headers, json=message | {"text": {"body": body}})
        if response.is_error:  # the body names the Meta error code (e.g. 131030: number not in the test list)
            log.error("whatsapp send refused: HTTP %s %s", response.status_code, response.text[:300])


class PacedSender:
    """Sends one message at a time, never two to the same person within the interval, up to a reply budget.

    The budget stops a loop from sending without end: once spent, replies are dropped and logged.
    """

    def __init__(
        self,
        messages,
        reply_budget: int,
        interval: float = SECONDS_BETWEEN_SENDS_TO_ONE_USER,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.messages = messages  # GraphMessages, or a fake in the tests
        self.replies_left = reply_budget
        self.interval = interval
        self.clock = clock
        self.sleep = sleep
        self.last_sent: dict[str, float] = {}
        self.lock = threading.Lock()

    def send(self, to: str, body: str) -> bool:
        with self.lock:
            if self.replies_left <= 0:
                log.warning("whatsapp reply budget spent: reply dropped")
                return False
            self.wait_for_slot(to)
            self.messages.create(to=to, body=body)
            self.last_sent[to] = self.clock()
            self.replies_left -= 1
            return True

    def wait_for_slot(self, to: str) -> None:
        wait = self.last_sent.get(to, float("-inf")) + self.interval - self.clock()
        if wait > 0:
            self.sleep(wait)


class WhatsAppChannel:
    """One agent, one more channel: every sender is a customer-mode session under the daily spend cap."""

    def __init__(
        self,
        agent,
        spend: DailySpend,
        sender: PacedSender,
        app_secret: str,
        verify_token: str,
        sessions: dict,
        customers: dict,
        fallback: str,
    ):
        self.agent = agent  # None when the agent could not start: the sender gets a fixed reply
        self.spend = spend
        self.sender = sender
        self.app_secret = app_secret
        self.verify_token = verify_token
        self.sessions = sessions  # shared with the web API: one place for every session
        self.customers = customers  # demo customer cards by id
        self.fallback_customer = fallback
        self.seen = SeenMessages()

    def challenge_answer(self, mode: str | None, token: str | None, challenge: str | None) -> str | None:
        """The hub.challenge to send back when Meta's GET carries our verify token, else None."""
        if mode != SUBSCRIBE_MODE or not token or not challenge:
            return None
        return challenge if hmac.compare_digest(token, self.verify_token) else None

    def is_signed(self, body: bytes, signature: str | None) -> bool:
        return is_signed(self.app_secret, body, signature)

    def first_time(self, message: InboundMessage) -> bool:
        return self.seen.first_time(message.message_id)

    def answer(self, message: InboundMessage) -> None:
        """Runs after the webhook returned: one turn of the agent, then one message back."""
        locale, country = caller_profile(message.wa_id)
        key = self.session_key(message.wa_id)
        session = self.session_for(key, country)
        reply = self.reply_to(message, key, session, locale)
        self.sender.send(message.wa_id, plain_text(reply))

    def reply_to(self, message: InboundMessage, key: str, session: Session, locale: str) -> str:
        if not message.text:
            return fixed_reply(locale, "whatsapp_text_only")
        if len(message.text) > MAX_MESSAGE_CHARS:
            return fixed_reply(locale, "whatsapp_too_long", limit=MAX_MESSAGE_CHARS)
        if self.spend.paused(Role.CUSTOMER):
            return fixed_reply(locale, "whatsapp_limit")
        if self.agent is None:
            return fixed_reply(locale, "whatsapp_unavailable")
        try:
            turn = self.agent.ask(
                session.customer_id, key, message.text, locale, Role.CUSTOMER, visitor_id=key, channel=CHANNEL
            )
        except Exception as error:  # the sender must not wait in silence; the trace keeps the failure
            log.error("whatsapp turn failed: %s", type(error).__name__)
            return fixed_reply(locale, "whatsapp_unavailable")
        self.spend.add(Role.CUSTOMER, turn["cost_usd"])
        return turn["reply"]

    def session_key(self, wa_id: str) -> str:
        digest = hmac.new(self.app_secret.encode(), wa_id.encode(), hashlib.sha256).hexdigest()
        return f"{CHANNEL}-{digest[:SESSION_KEY_HEX_CHARS]}"

    def session_for(self, key: str, country: str | None) -> Session:
        if key not in self.sessions:
            customer_id = self.customer_from(country)
            self.sessions[key] = Session(role=Role.CUSTOMER, customer_id=customer_id, channel=CHANNEL)
        return self.sessions[key]

    def customer_from(self, country: str | None) -> str:
        """The demo customer of the sender's country, else the stage customer."""
        for card in self.customers.values():
            if country and card.get("country") == country:
                return card["id"]
        return self.fallback_customer
