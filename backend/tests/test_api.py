"""API contract: health, access codes and roles, limits, and the customer switch."""

from dataclasses import replace
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from pymongo import MongoClient
from pymongo.errors import AutoReconnect

from copilot import api
from copilot.cart import CartPurchase
from copilot.checkout import Offer, Purchase
from copilot.config import Settings
from copilot.demo_reset import ResetResult
from copilot.favorites import UnknownProduct
from copilot.graph.nodes import UnknownCustomer
from copilot.roles import PURCHASES_PER_SESSION, Channel, Role
from copilot.spend import PAUSED_DETAIL
from copilot.store_feedback import UnknownVariant, Variant

UNREACHABLE = "mongodb://127.0.0.1:1/?serverSelectionTimeoutMS=200"
AGENT_CODE, CUSTOMER_CODE = "agent-test-code", "customer-test-code"


def settings_with_codes() -> Settings:
    return Settings(
        _env_file=None,
        mongodb_host=UNREACHABLE,
        access_code_agent=AGENT_CODE,
        access_code_customer=CUSTOMER_CODE,
        public_url="https://demo.example",
    )


def unreachable_atlas(settings, user, listeners=()) -> MongoClient:
    return MongoClient(UNREACHABLE, event_listeners=list(listeners))


def test_health_is_503_when_atlas_is_unreachable(monkeypatch):
    monkeypatch.setattr(api.db, "connect", unreachable_atlas)
    with TestClient(api.app) as client:
        response = client.get("/api/health")
    assert response.status_code == 503
    assert response.json()["status"] == "degraded"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(api.db, "connect", unreachable_atlas)
    monkeypatch.setattr(api, "get_settings", settings_with_codes)
    with TestClient(api.app) as test_client:
        yield test_client


def test_chat_rejects_an_unknown_session(client):
    assert client.post("/api/chat", json={"session_id": "nope", "message": "hi"}).status_code == 401


def test_chat_rejects_a_message_over_the_limit(client):
    too_long = "x" * (api.MAX_MESSAGE_CHARS + 1)
    assert client.post("/api/chat", json={"session_id": "nope", "message": too_long}).status_code == 422


def test_chat_rejects_a_language_the_screen_does_not_offer(client):
    response = client.post("/api/chat", json={"session_id": "nope", "message": "hi", "locale": "fr"})
    assert response.status_code == 422


def start(client, code: str, customer_id: str = "CUS-0001"):
    return client.post("/api/session", json={"access_code": code, "customer_id": customer_id})


def test_session_rejects_a_customer_outside_the_demo(client):
    assert start(client, CUSTOMER_CODE, "CUS-9999").status_code == 404


def test_session_rejects_a_wrong_access_code(client):
    assert start(client, "guess").status_code == 403


def test_the_access_code_decides_the_role(client):
    assert start(client, AGENT_CODE).json()["role"] == Role.AGENT
    customer = start(client, CUSTOMER_CODE).json()
    assert customer["role"] == Role.CUSTOMER


def test_role_is_closed_when_its_code_is_not_configured(client):
    api.app.state.settings = Settings(_env_file=None, access_code_customer=CUSTOMER_CODE)
    assert start(client, AGENT_CODE).status_code == 403


def test_customer_cannot_switch_customer(client):
    session_id = start(client, CUSTOMER_CODE).json()["session_id"]
    response = client.post("/api/session/customer", json={"session_id": session_id, "customer_id": "CUS-0001"})
    assert response.status_code == 403


class AuditCollection:
    def __init__(self):
        self.documents = []

    def insert_one(self, document):
        self.documents.append(document)


class FakeClient(dict):
    def close(self):
        pass


def test_agent_switch_is_audited(client):
    audit = AuditCollection()
    api.app.state.mongo = FakeClient({api.app.state.settings.mongodb_db: {api.db.MEMORY_AUDIT: audit}})
    session_id = start(client, AGENT_CODE).json()["session_id"]
    response = client.post("/api/session/customer", json={"session_id": session_id, "customer_id": "CUS-0001"})
    assert response.status_code == 200
    assert audit.documents[0]["op"] == "switch_customer"


def test_only_the_agent_gets_the_qr_address(client):
    customer_session = start(client, CUSTOMER_CODE).json()["session_id"]
    assert client.get("/api/qr", params={"session_id": customer_session}).status_code == 403
    agent_session = start(client, AGENT_CODE).json()["session_id"]
    url = client.get("/api/qr", params={"session_id": agent_session}).json()["url"]
    assert url == f"https://demo.example/?code={CUSTOMER_CODE}"


class EchoAgent:
    COST_USD = 0.002

    def ask(self, customer_id, session_id, text, locale, role, visitor_id=None, channel="web"):
        return {"reply": text, "role": role, "cost_usd": self.COST_USD}


class VisitorAgent:
    """Remembers whose long-term facts each turn would use."""

    def __init__(self):
        self.visitors = []

    def ask(self, customer_id, session_id, text, locale, role, visitor_id=None, channel="web"):
        self.visitors.append(visitor_id)
        return {"reply": text, "role": role, "cost_usd": 0.0}


def start_as_visitor(client, code: str, visitor_id: str):
    return client.post("/api/session", json={"access_code": code, "customer_id": "CUS-0001", "visitor_id": visitor_id})


def test_two_phones_on_the_same_customer_keep_their_facts_apart(client):
    api.app.state.agent = VisitorAgent()
    for visitor in ("phone-aaaa-1111", "phone-bbbb-2222"):
        send(client, start_as_visitor(client, CUSTOMER_CODE, visitor).json()["session_id"])
    assert api.app.state.agent.visitors == ["phone-aaaa-1111", "phone-bbbb-2222"]


def test_a_phone_without_a_visitor_id_keeps_facts_for_its_session(client):
    api.app.state.agent = VisitorAgent()
    session_id = start(client, CUSTOMER_CODE).json()["session_id"]
    send(client, session_id)
    assert api.app.state.agent.visitors == [session_id]


def test_the_projector_keeps_the_customer_own_facts(client):
    api.app.state.agent = VisitorAgent()
    send(client, start_as_visitor(client, AGENT_CODE, "projector-browser").json()["session_id"])
    assert api.app.state.agent.visitors == [None]


def test_a_malformed_visitor_id_is_refused(client):
    assert start_as_visitor(client, CUSTOMER_CODE, "../../x").status_code == 422


def test_the_session_role_reaches_the_agent(client):
    api.app.state.agent = EchoAgent()
    session_id = start(client, AGENT_CODE).json()["session_id"]
    turn = client.post("/api/chat", json={"session_id": session_id, "message": "hi"}).json()
    assert turn["role"] == Role.AGENT


class ChannelAgent:
    """Answers in Markdown and remembers the channel of each turn."""

    def __init__(self):
        self.channels = []

    def ask(self, customer_id, session_id, text, locale, role, visitor_id=None, channel="web"):
        self.channels.append(channel)
        return {"reply": "## Order\n**ORD-100006** is in transit", "role": role, "cost_usd": 0.0}


def ask_on(client, channel: str | None):
    session_id = start(client, CUSTOMER_CODE).json()["session_id"]
    body = {"session_id": session_id, "message": "where is my order?"}
    if channel is not None:
        body["channel"] = channel
    return client.post("/api/chat", json=body)


def test_the_store_chat_is_the_web_channel_and_keeps_markdown(client):
    api.app.state.agent = ChannelAgent()
    turn = ask_on(client, None).json()
    assert api.app.state.agent.channels == [Channel.WEB]
    assert turn["reply"].startswith("## Order")


def test_the_simulated_whatsapp_gets_the_text_the_real_channel_would_send(client):
    api.app.state.agent = ChannelAgent()
    turn = ask_on(client, Channel.WHATSAPP_SIM).json()
    assert api.app.state.agent.channels == [Channel.WHATSAPP_SIM]
    assert turn["reply"] == "Order\n*ORD-100006* is in transit"


def test_a_screen_cannot_claim_to_be_the_real_whatsapp(client):
    api.app.state.agent = ChannelAgent()
    assert ask_on(client, Channel.WHATSAPP).status_code == 422
    assert api.app.state.agent.channels == []


def send(client, session_id: str):
    return client.post("/api/chat", json={"session_id": session_id, "message": "hi"})


def test_a_visitor_has_no_message_limit(client):
    api.app.state.agent = EchoAgent()
    session_id = start(client, CUSTOMER_CODE).json()["session_id"]
    assert {send(client, session_id).status_code for _ in range(30)} == {200}


def test_visitors_pause_once_the_daily_budget_is_spent(client):
    api.app.state.agent = EchoAgent()
    api.app.state.spend.cap_usd = 2 * EchoAgent.COST_USD
    session_id = start(client, CUSTOMER_CODE).json()["session_id"]
    codes = [send(client, session_id).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
    assert send(client, session_id).json()["detail"] == PAUSED_DETAIL


def test_the_support_agent_is_never_paused(client):
    api.app.state.agent = EchoAgent()
    api.app.state.spend.cap_usd = 0.0
    session_id = start(client, AGENT_CODE).json()["session_id"]
    assert send(client, session_id).status_code == 200
    assert api.app.state.spend.spent_usd == 0.0  # the stage does not use the visitors' budget


class AgentWithoutCustomer:
    def ask(self, customer_id, session_id, text, locale, role, visitor_id=None, channel="web"):
        raise UnknownCustomer(customer_id)


def test_chat_for_a_customer_missing_from_the_data_is_404(client):
    session_id = start(client, CUSTOMER_CODE).json()["session_id"]
    api.app.state.agent = AgentWithoutCustomer()
    response = client.post("/api/chat", json={"session_id": session_id, "message": "hi"})
    assert response.status_code == 404
    assert "CUS-0001" in response.json()["detail"]


class ElectionAgent:
    """An agent whose turn fails as if Atlas had no primary for longer than the driver's retry."""

    def ask(self, customer_id, session_id, text, locale, role, visitor_id=None, channel="web"):
        raise AutoReconnect("no primary")


def test_a_turn_during_an_election_is_503_with_retry_after(client):
    api.app.state.agent = ElectionAgent()
    session = start(client, CUSTOMER_CODE).json()
    response = client.post("/api/chat", json={"session_id": session["session_id"], "message": "hi"})
    assert response.status_code == 503
    assert response.headers["Retry-After"] == str(api.RETRY_AFTER_SECONDS)


def test_a_turn_lost_to_an_election_spends_nothing(client):
    api.app.state.agent = ElectionAgent()
    session = start(client, CUSTOMER_CODE).json()
    send(client, session["session_id"])
    assert api.app.state.spend.spent_usd == 0.0


def test_only_the_agent_sees_the_cluster(client):
    customer_session = start(client, CUSTOMER_CODE).json()["session_id"]
    assert client.get("/api/cluster", params={"session_id": customer_session}).status_code == 403
    agent_session = start(client, AGENT_CODE).json()["session_id"]
    assert client.get("/api/cluster", params={"session_id": agent_session}).json() == {"primary": None, "changes": []}


class FakeCheckout:
    """Sells from a counter of units; records funnel steps in a list."""

    def __init__(self, units: int):
        self.units = units
        self.steps = []
        self.coat = Offer("PRD-0001", "Alder Wool Coat", "PRD-0001-NVY-M", "navy", "M", 195.99, "EUR", "WH-EU-MAD", 0)

    def offer(self, region):
        return replace(self.coat, available=self.units)

    def record_view(self, shopper, offer):
        self.steps.append("viewed")

    def close(self):
        pass

    def buy(self, shopper, offer):
        if self.units == 0:
            return Purchase(order=None, offer=offer)
        self.units -= 1
        order = {"_id": f"ORD-20000{self.units}", "totals": {"total": 1.0, "currency": "EUR"}}
        return Purchase(order=order, offer=replace(offer, available=self.units))


def buy(client, session_id):
    return client.post("/api/purchase", json={"session_id": session_id})


def test_purchase_is_503_without_the_checkout_user(client):
    api.app.state.checkout = None
    session_id = start(client, CUSTOMER_CODE).json()["session_id"]
    assert buy(client, session_id).status_code == 503


def test_customer_purchases_are_limited_per_session(client):
    api.app.state.checkout = FakeCheckout(units=PURCHASES_PER_SESSION[Role.CUSTOMER] + 10)
    session_id = start(client, CUSTOMER_CODE).json()["session_id"]
    codes = [buy(client, session_id).status_code for _ in range(PURCHASES_PER_SESSION[Role.CUSTOMER] + 1)]
    assert codes[-1] == 429 and set(codes[:-1]) == {200}


class FakeCart:
    """Places every cart unless a line is the sold-out product; remembers the lines it was given."""

    sold_out_product = "PRD-0009"
    seen: list = []

    def __init__(self, checkout):
        pass

    def buy(self, shopper, lines):
        FakeCart.seen = lines
        missing = [line for line in lines if line.product_id == self.sold_out_product]
        if missing:
            return CartPurchase(order=None, sold_out=missing)
        return CartPurchase(order={"_id": "ORD-300000", "totals": {"total": 2.0, "currency": "BRL"}})


def checkout_cart(client, session_id, *lines):
    body = {"session_id": session_id, "lines": [{"product_id": p, "color": "navy", "size": "M"} for p in lines]}
    return client.post("/api/store/checkout", json=body)


def test_a_cart_merges_repeated_lines_and_answers_with_the_transaction(client, monkeypatch):
    api.app.state.checkout = FakeCheckout(units=5)
    monkeypatch.setattr(api, "CartCheckout", FakeCart)
    session_id = start(client, CUSTOMER_CODE).json()["session_id"]
    answer = checkout_cart(client, session_id, "PRD-0001", "PRD-0001", "PRD-0002").json()
    assert answer["status"] == "placed" and answer["order_id"] == "ORD-300000"
    assert [(line.product_id, line.qty) for line in FakeCart.seen] == [("PRD-0001", 2), ("PRD-0002", 1)]
    assert answer["atlas"]["transaction"][0] == "inventory.findOneAndUpdate × 2"


def test_a_sold_out_cart_names_the_line_and_keeps_the_purchase(client, monkeypatch):
    api.app.state.checkout = FakeCheckout(units=5)
    monkeypatch.setattr(api, "CartCheckout", FakeCart)
    session_id = start(client, CUSTOMER_CODE).json()["session_id"]
    answer = checkout_cart(client, session_id, "PRD-0001", "PRD-0009").json()
    assert answer["status"] == "sold_out" and answer["order_id"] is None
    assert [line["product_id"] for line in answer["sold_out"]] == ["PRD-0009"]
    assert answer["purchases_left"] == PURCHASES_PER_SESSION[Role.CUSTOMER]


def test_an_empty_or_oversized_cart_is_refused(client, monkeypatch):
    api.app.state.checkout = FakeCheckout(units=5)
    monkeypatch.setattr(api, "CartCheckout", FakeCart)
    session_id = start(client, CUSTOMER_CODE).json()["session_id"]
    assert checkout_cart(client, session_id).status_code == 422
    assert checkout_cart(client, session_id, *["PRD-0001"] * 4).status_code == 422


def test_sold_out_is_an_answer_and_does_not_use_a_purchase(client):
    api.app.state.checkout = FakeCheckout(units=0)
    session_id = start(client, CUSTOMER_CODE).json()["session_id"]
    answer = buy(client, session_id).json()
    assert answer["status"] == "sold_out" and answer["order_id"] is None
    assert answer["purchases_left"] == PURCHASES_PER_SESSION[Role.CUSTOMER]


def test_the_offer_is_seen_once_per_session(client):
    checkout = FakeCheckout(units=2)
    api.app.state.checkout = checkout
    session_id = start(client, CUSTOMER_CODE).json()["session_id"]
    first = client.get("/api/offer", params={"session_id": session_id}).json()
    client.get("/api/offer", params={"session_id": session_id})
    assert checkout.steps == ["viewed"] and first["offer"]["low_stock"] is True


def test_only_the_agent_gets_the_live_feed(client):
    customer_session = start(client, CUSTOMER_CODE).json()["session_id"]
    assert client.get("/api/live", params={"session_id": customer_session}).status_code == 403


@pytest.fixture
def fake_reset(client, monkeypatch):
    """Reset demo against a stand-in database: counts the resets, never touches Atlas."""
    calls = []
    api.app.state.demo_reset = MongoClient(UNREACHABLE)["retail_demo"]
    api.app.state.last_reset = None
    monkeypatch.setattr(api, "live_purchase_count", lambda database: 3)
    monkeypatch.setattr(
        api, "reset_demo", lambda database: calls.append(database) or ResetResult(3, 2, 7, 4, 1612, "ORD-199001")
    )
    return calls


def reset_demo_as(client, code: str):
    session_id = start(client, code).json()["session_id"]
    return client.post("/api/reset", json={"session_id": session_id})


def test_only_the_agent_can_reset_the_demo(client, fake_reset):
    customer_session = start(client, CUSTOMER_CODE).json()["session_id"]
    assert client.get("/api/reset", params={"session_id": customer_session}).status_code == 403
    assert reset_demo_as(client, CUSTOMER_CODE).status_code == 403
    assert fake_reset == []


def test_the_reset_dialog_announces_the_live_purchases(client, fake_reset):
    agent_session = start(client, AGENT_CODE).json()["session_id"]
    assert client.get("/api/reset", params={"session_id": agent_session}).json() == {"live_purchases": 3}


def test_reset_answers_what_it_removed(client, fake_reset):
    answer = reset_demo_as(client, AGENT_CODE).json()
    assert answer["purchases_removed"] == 3 and answer["demo_order_id"] == "ORD-199001"


def test_reset_runs_once_per_cooldown(client, fake_reset):
    assert reset_demo_as(client, AGENT_CODE).status_code == 200
    assert reset_demo_as(client, AGENT_CODE).status_code == 429
    assert len(fake_reset) == 1


def test_reset_is_503_without_the_demo_reset_user(client):
    api.app.state.demo_reset = None
    assert reset_demo_as(client, AGENT_CODE).status_code == 503


def test_a_store_visitor_browses_as_guest_and_signs_in_to_buy(client, monkeypatch):
    api.app.state.checkout = FakeCheckout(units=5)
    monkeypatch.setattr(api, "CartCheckout", FakeCart)
    guest = start(client, CUSTOMER_CODE, api.GUEST_ID).json()
    assert guest["customer"]["id"] == api.GUEST_ID and guest["customer"]["region"] == "US"
    assert guest["customer"]["country"] == "US"
    session_id = guest["session_id"]
    assert checkout_cart(client, session_id, "PRD-0001").status_code == 409
    assert client.post("/api/chat", json={"session_id": session_id, "message": "hi"}).status_code in (409, 503)
    signed = client.post("/api/session/sign-in", json={"session_id": session_id, "customer_id": "CUS-0001"})
    assert signed.json()["session_id"] == session_id and signed.json()["customer"]["id"] == "CUS-0001"
    assert checkout_cart(client, session_id, "PRD-0001").json()["status"] == "placed"


def test_only_a_guest_signs_in_and_only_as_a_demo_customer(client):
    session_id = start(client, CUSTOMER_CODE).json()["session_id"]
    again = client.post("/api/session/sign-in", json={"session_id": session_id, "customer_id": "CUS-0001"})
    assert again.status_code == 409
    guest_id = start(client, CUSTOMER_CODE, api.GUEST_ID).json()["session_id"]
    unknown = client.post("/api/session/sign-in", json={"session_id": guest_id, "customer_id": "CUS-9999"})
    assert unknown.status_code == 404


def test_the_agent_never_works_as_guest(client):
    assert start(client, AGENT_CODE, api.GUEST_ID).status_code == 404


def test_the_version_names_the_release_and_when_it_started(client):
    answer = client.get("/api/version").json()
    assert answer["version"] == "dev" and answer["started_at"].endswith("+00:00")


class FakeFeedback:
    """«Avise-me» and reports in memory: PRD-0004 has indigo 40 only."""

    def __init__(self):
        self.requests = {}
        self.reports = []

    def variant(self, product_id, color, size):
        if (product_id, color, size) != ("PRD-0004", "indigo", "40"):
            raise UnknownVariant("no such variant")
        return Variant(product_id, "Juniper Denim Jeans", "PRD-0004-IND-40", color, size)

    def ask_restock(self, shopper, request):
        document = {"sku": request.variant.sku, "color": "indigo", "size": "40", "region": shopper.region}
        self.requests[request.variant.sku] = {**document, "channel": request.channel.value, "phone": request.whatsapp}
        return self.requests[request.variant.sku]

    def waiting(self, shopper, product_id):
        return list(self.requests.values())

    def cancel_restock(self, shopper, sku):
        return self.requests.pop(sku, None) is not None

    def report(self, shopper, product_id, reason, text):
        self.reports.append((shopper.customer_id, product_id, reason.value, text))


def ask(client, session_id, **extra):
    body = {"session_id": session_id, "product_id": "PRD-0004", "color": "indigo", "size": "40", **extra}
    return client.post("/api/store/restock", json=body)


def test_a_customer_asks_to_be_told_sees_it_and_cancels(client):
    api.app.state.feedback = FakeFeedback()
    session_id = start(client, CUSTOMER_CODE).json()["session_id"]
    answer = ask(client, session_id).json()
    assert answer["request"]["channel"] == "mira" and "phone" not in answer["request"]
    listed = client.get(f"/api/store/products/PRD-0004/restock?session_id={session_id}").json()["requests"]
    assert [r["sku"] for r in listed] == ["PRD-0004-IND-40"]
    cancelled = client.delete(f"/api/store/restock/PRD-0004-IND-40?session_id={session_id}").json()
    assert cancelled == {"cancelled": True}


def test_whatsapp_needs_a_number_and_keeps_its_digits(client):
    api.app.state.feedback = FakeFeedback()
    session_id = start(client, CUSTOMER_CODE).json()["session_id"]
    assert ask(client, session_id, channel="whatsapp").status_code == 422
    assert ask(client, session_id, channel="whatsapp", whatsapp="+34 600 111 222").status_code == 200
    assert api.app.state.feedback.requests["PRD-0004-IND-40"]["phone"] == "34600111222"


def test_an_unknown_variant_is_404_and_a_visitor_must_sign_in(client):
    api.app.state.feedback = FakeFeedback()
    session_id = start(client, CUSTOMER_CODE).json()["session_id"]
    assert ask(client, session_id, size="42").status_code == 404
    guest = start(client, CUSTOMER_CODE, api.GUEST_ID).json()["session_id"]
    assert ask(client, guest).status_code == 409
    assert client.get(f"/api/store/products/PRD-0004/restock?session_id={guest}").json() == {"requests": []}


def test_a_report_needs_a_listed_reason_and_text(client):
    api.app.state.feedback = FakeFeedback()
    session_id = start(client, CUSTOMER_CODE).json()["session_id"]
    report = {"session_id": session_id, "product_id": "PRD-0001", "reason": "price", "text": "Preço diferente"}
    assert client.post("/api/store/report", json=report).json()["recorded"] == "price"
    assert client.post("/api/store/report", json={**report, "reason": "order"}).status_code == 422
    assert client.post("/api/store/report", json={**report, "text": ""}).status_code == 422
    assert api.app.state.feedback.reports == [("CUS-0001", "PRD-0001", "price", "Preço diferente")]


def test_store_feedback_is_503_without_the_checkout_user(client):
    api.app.state.feedback = None
    session_id = start(client, CUSTOMER_CODE).json()["session_id"]
    assert ask(client, session_id).status_code == 503


class FakeFavorites:
    """Favorites in memory: PRD-0007 exists, PRD-9999 does not."""

    def __init__(self):
        self.saved = {}

    def save(self, shopper, product_id):
        if product_id == "PRD-9999":
            raise UnknownProduct(product_id)
        document = {
            "productId": product_id,
            "name": "Alder Wool Coat",
            "image": "coat",
            "color": "camel",
            "savedAt": datetime(2026, 12, 23, tzinfo=UTC),
        }
        return self.saved.setdefault(product_id, document)

    def remove(self, shopper, product_id):
        return self.saved.pop(product_id, None) is not None

    def listed(self, shopper):
        return list(self.saved.values())


def test_a_customer_saves_lists_and_removes_a_favorite(client):
    api.app.state.favorites = FakeFavorites()
    session_id = start(client, CUSTOMER_CODE).json()["session_id"]
    saved = client.put(f"/api/store/favorites/PRD-0007?session_id={session_id}").json()
    assert saved["favorite"]["product_id"] == "PRD-0007" and saved["atlas"]["write"] == "favorites.insertOne"
    listed = client.get(f"/api/store/favorites?session_id={session_id}").json()
    assert [row["name"] for row in listed["favorites"]] == ["Alder Wool Coat"] and listed["atlas"]["sources"] == [
        "favorites"
    ]
    assert client.delete(f"/api/store/favorites/PRD-0007?session_id={session_id}").json()["removed"] is True
    assert client.get(f"/api/store/favorites?session_id={session_id}").json()["favorites"] == []


def test_a_visitor_has_no_favorites_and_must_sign_in_to_save(client):
    api.app.state.favorites = FakeFavorites()
    guest = start(client, CUSTOMER_CODE, api.GUEST_ID).json()["session_id"]
    assert client.get(f"/api/store/favorites?session_id={guest}").json()["favorites"] == []
    assert client.put(f"/api/store/favorites/PRD-0007?session_id={guest}").status_code == 409


def test_an_unknown_product_is_404_and_favorites_are_503_without_the_checkout_user(client):
    api.app.state.favorites = FakeFavorites()
    session_id = start(client, CUSTOMER_CODE).json()["session_id"]
    assert client.put(f"/api/store/favorites/PRD-9999?session_id={session_id}").status_code == 404
    api.app.state.favorites = None
    assert client.put(f"/api/store/favorites/PRD-0007?session_id={session_id}").status_code == 503
