"""WhatsApp channel through the Twilio Sandbox (DIF-07). Same agent, same guardrails, customer mode only.

Twilio POSTs each incoming message as a form to WEBHOOK_PATH. The API checks the
X-Twilio-Signature against the public address configured in Twilio, drops repeats
(Twilio may retry), answers at once with empty TwiML and runs the turn in the background:
a slow answer inside the webhook would be Twilio error 11200. The reply goes back through
the Messages API, at most one send every 3 s (sandbox limit for the whole number).

The phone number is never stored: the session key is an HMAC of the WhatsApp id, keyed with
the Twilio Auth Token. The number's calling code picks the answer language and the demo customer.
"""

import hashlib
import hmac
import logging
import re
import threading
import time
from collections import OrderedDict
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from twilio.request_validator import RequestValidator

from copilot.replies import fixed_reply
from copilot.roles import Channel, Role
from copilot.sessions import MAX_MESSAGE_CHARS, Session
from copilot.spend import DailySpend

log = logging.getLogger("copilot.whatsapp")

WEBHOOK_PATH = "/api/whatsapp/webhook"
CHANNEL = Channel.WHATSAPP
EMPTY_TWIML = '<?xml version="1.0" encoding="UTF-8"?><Response></Response>'
SANDBOX_SECONDS_BETWEEN_SENDS = 3.0
MAX_REPLY_CHARS = 1500  # Twilio refuses a body over 1,600 characters (error 21617)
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
    message_sid: str
    sender: str  # "whatsapp:+<number>": only used to send the reply, never stored
    wa_id: str  # WhatsApp id, normally the number without "+"
    text: str
    media_count: int

    @classmethod
    def from_form(cls, form: Mapping[str, str]) -> "InboundMessage":
        sender = form.get("From", "")
        return cls(
            message_sid=form.get("MessageSid", ""),
            sender=sender,
            wa_id=form.get("WaId") or sender.removeprefix("whatsapp:").lstrip("+"),
            text=form.get("Body", "").strip(),
            media_count=int(form.get("NumMedia") or 0),
        )


def caller_profile(wa_id: str) -> tuple[str, str | None]:
    """(locale, demo country) from the number's calling code."""
    for code in sorted(CALLING_CODES, key=len, reverse=True):
        if wa_id.startswith(code):
            return CALLING_CODES[code]
    return DEFAULT_PROFILE


def plain_text(reply: str) -> str:
    """The agent's answer as WhatsApp text: *bold*, no headings, within Twilio's size limit."""
    text = MARKDOWN_HEADING.sub("", MARKDOWN_BOLD.sub(r"*\1*", reply)).strip()
    if len(text) <= MAX_REPLY_CHARS:
        return text
    return text[: MAX_REPLY_CHARS - 1].rstrip() + "…"


class SeenMessages:
    """MessageSids already accepted, so a Twilio retry is not answered twice. Bounded."""

    def __init__(self, kept: int = SEEN_MESSAGES_KEPT):
        self.kept = kept
        self.sids: OrderedDict[str, None] = OrderedDict()
        self.lock = threading.Lock()

    def first_time(self, sid: str) -> bool:
        with self.lock:
            if sid in self.sids:
                return False
            self.sids[sid] = None
            if len(self.sids) > self.kept:
                self.sids.popitem(last=False)
            return True


class PacedSender:
    """Sends through the Twilio Messages API, one message every few seconds, up to a reply budget.

    The budget protects the trial credit (100 free messages in all): once spent, replies are dropped and logged.
    """

    def __init__(
        self,
        messages,
        from_number: str,
        reply_budget: int,
        interval: float = SANDBOX_SECONDS_BETWEEN_SENDS,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.messages = messages  # twilio Client().messages
        self.from_number = from_number
        self.replies_left = reply_budget
        self.interval = interval
        self.clock = clock
        self.sleep = sleep
        self.last_sent = float("-inf")
        self.lock = threading.Lock()

    def send(self, to: str, body: str) -> bool:
        with self.lock:
            if self.replies_left <= 0:
                log.warning("whatsapp reply budget spent: reply dropped")
                return False
            self.wait_for_slot()
            self.messages.create(from_=self.from_number, to=to, body=body)
            self.last_sent = self.clock()
            self.replies_left -= 1
            return True

    def wait_for_slot(self) -> None:
        wait = self.last_sent + self.interval - self.clock()
        if wait > 0:
            self.sleep(wait)


class WhatsAppChannel:
    """One agent, one more channel: every sender is a customer-mode session under the daily spend cap."""

    def __init__(
        self,
        agent,
        spend: DailySpend,
        sender: PacedSender,
        auth_token: str,
        sessions: dict,
        customers: dict,
        fallback: str,
    ):
        self.agent = agent  # None when the agent could not start: the sender gets a fixed reply
        self.spend = spend
        self.sender = sender
        self.validator = RequestValidator(auth_token)
        self.key_secret = auth_token.encode()
        self.sessions = sessions  # shared with the web API: one place for every session
        self.customers = customers  # demo customer cards by id
        self.fallback_customer = fallback
        self.seen = SeenMessages()

    def is_signed(self, url: str, form: Mapping[str, str], signature: str | None) -> bool:
        return bool(signature) and self.validator.validate(url, dict(form), signature)

    def first_time(self, message: InboundMessage) -> bool:
        return self.seen.first_time(message.message_sid)

    def answer(self, message: InboundMessage) -> None:
        """Runs after the webhook returned: one turn of the agent, then one message back."""
        locale, country = caller_profile(message.wa_id)
        key = self.session_key(message.wa_id)
        session = self.session_for(key, country)
        reply = self.reply_to(message, key, session, locale)
        self.sender.send(message.sender, plain_text(reply))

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
        digest = hmac.new(self.key_secret, wa_id.encode(), hashlib.sha256).hexdigest()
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
