"""WhatsApp channel (DIF-07): Twilio signature, repeats, limits, language, and the paced sender."""

from urllib.parse import urlencode

import pytest
from fastapi.testclient import TestClient
from twilio.request_validator import RequestValidator

from copilot import api
from copilot.config import Settings
from copilot.roles import Channel, Role
from copilot.spend import DailySpend
from copilot.whatsapp import (
    MAX_REPLY_CHARS,
    WEBHOOK_PATH,
    InboundMessage,
    PacedSender,
    WhatsAppChannel,
    caller_profile,
    plain_text,
)
from tests.test_api import unreachable_atlas

TOKEN = "twilio-test-token"
PUBLIC_URL = "https://demo.example"
WEBHOOK_URL = PUBLIC_URL + WEBHOOK_PATH
BRAZIL_SENDER = "5511900000000"
CUSTOMERS = {
    "CUS-0001": {"id": "CUS-0001", "country": "DE"},
    "CUS-0100": {"id": "CUS-0100", "country": "BR"},
}


class FakeMessages:
    """Stands in for twilio Client().messages: records what would be sent."""

    def __init__(self):
        self.sent = []

    def create(self, from_, to, body):
        self.sent.append({"from": from_, "to": to, "body": body})


COST_USD = 0.002


class RecordingAgent:
    def __init__(self):
        self.calls = []

    def ask(self, customer_id, session_id, text, locale, role, visitor_id=None, channel="web"):
        self.calls.append(
            {
                "customer_id": customer_id,
                "session_id": session_id,
                "locale": locale,
                "role": role,
                "visitor_id": visitor_id,
                "channel": channel,
            }
        )
        return {"reply": f"**Answer** to: {text}", "cost_usd": COST_USD}


class BrokenAgent:
    def ask(self, *args, **kwargs):
        raise RuntimeError("LLM down")


@pytest.fixture
def outbox():
    return FakeMessages()


@pytest.fixture
def agent():
    return RecordingAgent()


@pytest.fixture
def client(monkeypatch, outbox, agent):
    monkeypatch.setattr(api.db, "connect", unreachable_atlas)
    monkeypatch.setattr(api, "get_settings", lambda: Settings(_env_file=None, public_url=PUBLIC_URL))
    with TestClient(api.app) as test_client:
        sender = PacedSender(outbox, "whatsapp:+14155238886", reply_budget=50, interval=0)
        spend = DailySpend(cap_usd=2 * COST_USD)
        api.app.state.whatsapp = WhatsAppChannel(
            agent, spend, sender, TOKEN, api.app.state.sessions, CUSTOMERS, fallback="CUS-0001"
        )
        yield test_client


def twilio_form(text="Where is my order?", sid="SM1", wa_id=BRAZIL_SENDER, media=0) -> dict:
    return {"MessageSid": sid, "From": f"whatsapp:+{wa_id}", "WaId": wa_id, "Body": text, "NumMedia": str(media)}


def post_signed(client, form: dict, token: str = TOKEN):
    signature = RequestValidator(token).compute_signature(WEBHOOK_URL, form)
    headers = {"X-Twilio-Signature": signature, "Content-Type": "application/x-www-form-urlencoded"}
    return client.post(WEBHOOK_PATH, content=urlencode(form), headers=headers)


def test_a_signed_message_gets_the_agent_answer_back_on_whatsapp(client, outbox, agent):
    response = post_signed(client, twilio_form())
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/xml")
    assert outbox.sent == [
        {"from": "whatsapp:+14155238886", "to": f"whatsapp:+{BRAZIL_SENDER}", "body": "*Answer* to: Where is my order?"}
    ]
    assert agent.calls[0]["role"] == Role.CUSTOMER
    assert agent.calls[0]["channel"] == Channel.WHATSAPP


def test_a_brazilian_number_gets_portuguese_and_the_brazilian_customer(client, agent):
    post_signed(client, twilio_form())
    assert agent.calls[0]["locale"] == "pt-BR"
    assert agent.calls[0]["customer_id"] == "CUS-0100"


def test_the_session_key_does_not_carry_the_phone_number(client, agent):
    post_signed(client, twilio_form())
    session_id = agent.calls[0]["session_id"]
    assert session_id.startswith("whatsapp-") and BRAZIL_SENDER not in session_id
    assert api.app.state.sessions[session_id].channel == "whatsapp"


def test_each_sender_keeps_long_term_facts_of_their_own(client, agent):
    post_signed(client, twilio_form())
    assert agent.calls[0]["visitor_id"] == agent.calls[0]["session_id"]  # the hashed sender, never the phone


def test_a_wrong_signature_is_refused_and_nothing_runs(client, outbox, agent):
    response = post_signed(client, twilio_form(), token="someone-else")
    assert response.status_code == 403
    assert outbox.sent == [] and agent.calls == []


def test_a_missing_signature_is_refused(client):
    response = client.post(WEBHOOK_PATH, data=twilio_form())
    assert response.status_code == 403


def test_a_twilio_retry_is_answered_once(client, outbox):
    post_signed(client, twilio_form(sid="SM-same"))
    post_signed(client, twilio_form(sid="SM-same"))
    assert len(outbox.sent) == 1


def test_the_channel_is_503_when_twilio_is_not_configured(client):
    api.app.state.whatsapp = None
    assert post_signed(client, twilio_form()).status_code == 503


def test_media_without_text_gets_a_fixed_reply_without_the_llm(client, outbox, agent):
    post_signed(client, twilio_form(text="", media=1))
    assert agent.calls == []
    assert "texto" in outbox.sent[0]["body"]


def test_senders_pause_once_the_daily_budget_is_spent(client, outbox, agent):
    for index in range(3):
        post_signed(client, twilio_form(sid=f"SM{index}"))
    assert len(agent.calls) == 2
    assert "limite" in outbox.sent[-1]["body"]


def test_a_failed_turn_tells_the_sender_and_spends_nothing(client, outbox):
    api.app.state.whatsapp.agent = BrokenAgent()
    post_signed(client, twilio_form())
    assert "indisponível" in outbox.sent[0]["body"]
    assert api.app.state.whatsapp.spend.spent_usd == 0.0


def test_a_long_question_is_not_sent_to_the_agent(client, outbox, agent):
    post_signed(client, twilio_form(text="x" * (api.MAX_MESSAGE_CHARS + 1)))
    assert agent.calls == []
    assert str(api.MAX_MESSAGE_CHARS) in outbox.sent[0]["body"]


@pytest.mark.parametrize(
    ("wa_id", "profile"),
    [("5511999", ("pt-BR", "BR")), ("5255123", ("es", "MX")), ("14155550100", ("en", "US")), ("4930123", ("en", None))],
)
def test_the_calling_code_picks_language_and_country(wa_id, profile):
    assert caller_profile(wa_id) == profile


def test_plain_text_fits_the_twilio_limit_and_drops_headings():
    assert plain_text("## Order\n**Shipped**") == "Order\n*Shipped*"
    assert len(plain_text("a" * 5000)) == MAX_REPLY_CHARS


def test_the_sender_waits_between_messages_and_stops_at_the_budget():
    now = [100.0]
    waits = []

    def sleep(seconds):
        waits.append(seconds)
        now[0] += seconds

    outbox = FakeMessages()
    sender = PacedSender(outbox, "whatsapp:+1", reply_budget=2, interval=3.0, clock=lambda: now[0], sleep=sleep)
    assert sender.send("a", "1") and sender.send("b", "2")
    assert not sender.send("c", "3")
    assert waits == [3.0] and len(outbox.sent) == 2


def test_the_wa_id_falls_back_to_the_sender_number():
    form = {"MessageSid": "SM1", "From": "whatsapp:+5511999", "Body": " hi "}
    message = InboundMessage.from_form(form)
    assert message.wa_id == "5511999" and message.text == "hi" and message.media_count == 0
