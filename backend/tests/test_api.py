"""API contract: health, access codes and roles, limits, and the customer switch."""

import pytest
from fastapi.testclient import TestClient
from pymongo import MongoClient
from pymongo.errors import AutoReconnect

from copilot import api
from copilot.config import Settings
from copilot.graph.nodes import UnknownCustomer
from copilot.roles import MESSAGES_PER_MINUTE, MESSAGES_PER_SESSION, Role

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
    assert customer["messages_left"] == MESSAGES_PER_SESSION[Role.CUSTOMER]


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
    def ask(self, customer_id, session_id, text, locale, role):
        return {"reply": text, "role": role}


def test_the_session_role_reaches_the_agent(client):
    api.app.state.agent = EchoAgent()
    session_id = start(client, AGENT_CODE).json()["session_id"]
    turn = client.post("/api/chat", json={"session_id": session_id, "message": "hi"}).json()
    assert turn["role"] == Role.AGENT


def test_customer_messages_per_minute_are_limited(client):
    api.app.state.agent = EchoAgent()
    session_id = start(client, CUSTOMER_CODE).json()["session_id"]
    codes = [
        client.post("/api/chat", json={"session_id": session_id, "message": "hi"}).status_code
        for _ in range(MESSAGES_PER_MINUTE[Role.CUSTOMER] + 1)
    ]
    assert codes[-1] == 429 and set(codes[:-1]) == {200}


class AgentWithoutCustomer:
    def ask(self, customer_id, session_id, text, locale, role):
        raise UnknownCustomer(customer_id)


def test_chat_for_a_customer_missing_from_the_data_is_404(client):
    session_id = start(client, CUSTOMER_CODE).json()["session_id"]
    api.app.state.agent = AgentWithoutCustomer()
    response = client.post("/api/chat", json={"session_id": session_id, "message": "hi"})
    assert response.status_code == 404
    assert "CUS-0001" in response.json()["detail"]


class ElectionAgent:
    """An agent whose turn fails as if Atlas had no primary for longer than the driver's retry."""

    def ask(self, customer_id, session_id, text, locale, role):
        raise AutoReconnect("no primary")


def test_a_turn_during_an_election_is_503_with_retry_after(client):
    api.app.state.agent = ElectionAgent()
    session = start(client, CUSTOMER_CODE).json()
    response = client.post("/api/chat", json={"session_id": session["session_id"], "message": "hi"})
    assert response.status_code == 503
    assert response.headers["Retry-After"] == str(api.RETRY_AFTER_SECONDS)


def test_a_turn_lost_to_an_election_does_not_spend_a_message(client):
    api.app.state.agent = ElectionAgent()
    session = start(client, CUSTOMER_CODE).json()
    client.post("/api/chat", json={"session_id": session["session_id"], "message": "hi"})
    assert api.app.state.sessions[session["session_id"]].messages_left() == session["messages_left"]


def test_only_the_agent_sees_the_cluster(client):
    customer_session = start(client, CUSTOMER_CODE).json()["session_id"]
    assert client.get("/api/cluster", params={"session_id": customer_session}).status_code == 403
    agent_session = start(client, AGENT_CODE).json()["session_id"]
    assert client.get("/api/cluster", params={"session_id": agent_session}).json() == {"primary": None, "changes": []}
