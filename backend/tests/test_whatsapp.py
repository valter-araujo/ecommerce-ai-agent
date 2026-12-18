"""WhatsApp channel (DIF-07, Meta Cloud API): webhook check, signature, repeats, limits, language, paced sender."""

import hashlib
import hmac
import json

import pytest
from fastapi.testclient import TestClient

from copilot import api
from copilot.config import Settings
from copilot.roles import Channel, Role
from copilot.spend import DailySpend
from copilot.whatsapp import (
    MAX_REPLY_CHARS,
    WEBHOOK_PATH,
    GraphMessages,
    InboundMessage,
    PacedSender,
    WhatsAppChannel,
    caller_profile,
    plain_text,
)
from tests.test_api import unreachable_atlas

APP_SECRET = "meta-test-app-secret"
VERIFY_TOKEN = "meta-test-verify-token"
BRAZIL_SENDER = "5511900000000"
CUSTOMERS = {
    "CUS-0001": {"id": "CUS-0001", "country": "DE"},
    "CUS-0100": {"id": "CUS-0100", "country": "BR"},
}
COST_USD = 0.002


class FakeMessages:
    """Stands in for GraphMessages: records what would be sent."""

    def __init__(self):
        self.sent = []

    def create(self, to, body):
        self.sent.append({"to": to, "body": body})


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
    monkeypatch.setattr(api, "get_settings", lambda: Settings(_env_file=None))
    with TestClient(api.app) as test_client:
        sender = PacedSender(outbox, reply_budget=50, interval=0)
        spend = DailySpend(cap_usd=2 * COST_USD)
        api.app.state.whatsapp = WhatsAppChannel(
            agent, spend, sender, APP_SECRET, VERIFY_TOKEN, api.app.state.sessions, CUSTOMERS, fallback="CUS-0001"
        )
        yield test_client


def text_event(text="Where is my order?", message_id="wamid.1", wa_id=BRAZIL_SENDER) -> dict:
    return {"from": wa_id, "id": message_id, "timestamp": "1766060000", "type": "text", "text": {"body": text}}


def meta_payload(*events: dict, statuses: list | None = None) -> dict:
    """The shape Meta posts: entry[].changes[] with field "messages" (get-started sample, Nov 2026)."""
    value = {"messaging_product": "whatsapp", "metadata": {"phone_number_id": "123"}}
    value |= {"messages": list(events)} if events else {"statuses": statuses or []}
    return {
        "object": "whatsapp_business_account",
        "entry": [{"id": "WABA", "changes": [{"field": "messages", "value": value}]}],
    }


def post_signed(client, payload: dict, secret: str = APP_SECRET):
    body = json.dumps(payload).encode()
    signature = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    headers = {"X-Hub-Signature-256": signature, "Content-Type": "application/json"}
    return client.post(WEBHOOK_PATH, content=body, headers=headers)


def subscribe(client, token: str = VERIFY_TOKEN, mode: str = "subscribe"):
    return client.get(WEBHOOK_PATH, params={"hub.mode": mode, "hub.verify_token": token, "hub.challenge": "1158201444"})


def test_meta_check_with_our_verify_token_gets_the_challenge_back(client):
    response = subscribe(client)
    assert response.status_code == 200 and response.text == "1158201444"


@pytest.mark.parametrize(("token", "mode"), [("someone-else", "subscribe"), (VERIFY_TOKEN, "unsubscribe")])
def test_meta_check_with_a_wrong_token_or_mode_is_refused(client, token, mode):
    assert subscribe(client, token, mode).status_code == 403


def test_a_signed_message_gets_the_agent_answer_back_on_whatsapp(client, outbox, agent):
    response = post_signed(client, meta_payload(text_event()))
    assert response.status_code == 200
    assert outbox.sent == [{"to": BRAZIL_SENDER, "body": "*Answer* to: Where is my order?"}]
    assert agent.calls[0]["role"] == Role.CUSTOMER
    assert agent.calls[0]["channel"] == Channel.WHATSAPP


def test_every_message_of_a_batch_is_answered(client, outbox):
    post_signed(client, meta_payload(text_event(message_id="wamid.a"), text_event(message_id="wamid.b")))
    assert len(outbox.sent) == 2


def test_delivery_statuses_run_nothing(client, outbox, agent):
    response = post_signed(client, meta_payload(statuses=[{"id": "wamid.1", "status": "read"}]))
    assert response.status_code == 200
    assert outbox.sent == [] and agent.calls == []


def test_a_brazilian_number_gets_portuguese_and_the_brazilian_customer(client, agent):
    post_signed(client, meta_payload(text_event()))
    assert agent.calls[0]["locale"] == "pt-BR"
    assert agent.calls[0]["customer_id"] == "CUS-0100"


def test_the_session_key_does_not_carry_the_phone_number(client, agent):
    post_signed(client, meta_payload(text_event()))
    session_id = agent.calls[0]["session_id"]
    assert session_id.startswith("whatsapp-") and BRAZIL_SENDER not in session_id
    assert api.app.state.sessions[session_id].channel == "whatsapp"


def test_each_sender_keeps_long_term_facts_of_their_own(client, agent):
    post_signed(client, meta_payload(text_event()))
    assert agent.calls[0]["visitor_id"] == agent.calls[0]["session_id"]  # the hashed sender, never the phone


def test_a_wrong_signature_is_refused_and_nothing_runs(client, outbox, agent):
    response = post_signed(client, meta_payload(text_event()), secret="someone-else")
    assert response.status_code == 403
    assert outbox.sent == [] and agent.calls == []


def test_a_missing_signature_is_refused(client):
    response = client.post(WEBHOOK_PATH, json=meta_payload(text_event()))
    assert response.status_code == 403


def test_a_signed_body_that_is_not_json_is_refused(client):
    body = b"not json"
    signature = "sha256=" + hmac.new(APP_SECRET.encode(), body, hashlib.sha256).hexdigest()
    response = client.post(WEBHOOK_PATH, content=body, headers={"X-Hub-Signature-256": signature})
    assert response.status_code == 400


def test_a_meta_retry_is_answered_once(client, outbox):
    post_signed(client, meta_payload(text_event(message_id="wamid.same")))
    post_signed(client, meta_payload(text_event(message_id="wamid.same")))
    assert len(outbox.sent) == 1


def test_the_channel_is_503_when_meta_is_not_configured(client):
    api.app.state.whatsapp = None
    assert post_signed(client, meta_payload(text_event())).status_code == 503
    assert subscribe(client).status_code == 503


def test_media_without_text_gets_a_fixed_reply_without_the_llm(client, outbox, agent):
    audio = {"from": BRAZIL_SENDER, "id": "wamid.audio", "type": "audio", "audio": {"id": "media-1"}}
    post_signed(client, meta_payload(audio))
    assert agent.calls == []
    assert "texto" in outbox.sent[0]["body"]


def test_senders_pause_once_the_daily_budget_is_spent(client, outbox, agent):
    for index in range(3):
        post_signed(client, meta_payload(text_event(message_id=f"wamid.{index}")))
    assert len(agent.calls) == 2
    assert "limite" in outbox.sent[-1]["body"]


def test_a_failed_turn_tells_the_sender_and_spends_nothing(client, outbox):
    api.app.state.whatsapp.agent = BrokenAgent()
    post_signed(client, meta_payload(text_event()))
    assert "indisponível" in outbox.sent[0]["body"]
    assert api.app.state.whatsapp.spend.spent_usd == 0.0


def test_a_long_question_is_not_sent_to_the_agent(client, outbox, agent):
    post_signed(client, meta_payload(text_event(text="x" * (api.MAX_MESSAGE_CHARS + 1))))
    assert agent.calls == []
    assert str(api.MAX_MESSAGE_CHARS) in outbox.sent[0]["body"]


@pytest.mark.parametrize(
    ("wa_id", "profile"),
    [("5511999", ("pt-BR", "BR")), ("5255123", ("es", "MX")), ("14155550100", ("en", "US")), ("4930123", ("en", None))],
)
def test_the_calling_code_picks_language_and_country(wa_id, profile):
    assert caller_profile(wa_id) == profile


def test_plain_text_fits_a_phone_screen_and_drops_headings():
    assert plain_text("## Order\n**Shipped**") == "Order\n*Shipped*"
    assert len(plain_text("a" * 5000)) == MAX_REPLY_CHARS


def test_the_sender_waits_only_between_messages_to_the_same_person_and_stops_at_the_budget():
    now = [100.0]
    waits = []

    def sleep(seconds):
        waits.append(seconds)
        now[0] += seconds

    outbox = FakeMessages()
    sender = PacedSender(outbox, reply_budget=3, interval=6.0, clock=lambda: now[0], sleep=sleep)
    assert sender.send("a", "1") and sender.send("b", "2") and sender.send("a", "3")
    assert not sender.send("c", "4")
    assert waits == [6.0] and len(outbox.sent) == 3


class FakeResponse:
    is_error = False
    status_code = 200
    text = "{}"


class FakeHttp:
    def __init__(self):
        self.calls = []

    def post(self, url, headers, json):
        self.calls.append({"url": url, "headers": headers, "json": json})
        return FakeResponse()


def test_graph_messages_posts_a_text_message_as_the_meta_docs_show():
    http = FakeHttp()
    GraphMessages(http, "106540352242922", "token-1", "v26.0").create(to=BRAZIL_SENDER, body="Oi")
    call = http.calls[0]
    assert call["url"] == "https://graph.facebook.com/v26.0/106540352242922/messages"
    assert call["headers"] == {"Authorization": "Bearer token-1"}
    assert call["json"] == {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": BRAZIL_SENDER,
        "type": "text",
        "text": {"body": "Oi"},
    }


def test_inbound_text_is_trimmed_and_other_types_have_no_text():
    message = InboundMessage.from_event(text_event(text=" hi "))
    assert message.text == "hi" and message.wa_id == BRAZIL_SENDER and message.message_id == "wamid.1"
    assert InboundMessage.from_event({"from": "1", "id": "x", "type": "image"}).text == ""


def test_the_channel_stays_off_until_the_number_id_and_the_three_secrets_exist():
    assert Settings(_env_file=None).missing_whatsapp_settings()[0].startswith("META_PHONE_NUMBER_ID")
    ready = Settings(
        _env_file=None,
        meta_phone_number_id="123",
        meta_app_secret="a",
        meta_whatsapp_token="b",
        meta_webhook_verify_token="c",
    )
    assert ready.missing_whatsapp_settings() == []
