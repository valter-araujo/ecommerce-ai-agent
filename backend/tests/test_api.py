"""Health endpoint reports Atlas reachability without crashing."""

from fastapi.testclient import TestClient
from pymongo import MongoClient

from copilot import api
from copilot.graph.nodes import UnknownCustomer

UNREACHABLE = "mongodb://127.0.0.1:1/?serverSelectionTimeoutMS=200"


def unreachable_atlas(settings, user) -> MongoClient:
    return MongoClient(UNREACHABLE)


def test_health_is_503_when_atlas_is_unreachable(monkeypatch):
    monkeypatch.setattr(api.db, "connect", unreachable_atlas)
    with TestClient(api.app) as client:
        response = client.get("/api/health")
    assert response.status_code == 503
    assert response.json()["status"] == "degraded"


def test_chat_rejects_unknown_session(monkeypatch):
    monkeypatch.setattr(api.db, "connect", unreachable_atlas)
    with TestClient(api.app) as client:
        assert client.post("/api/chat", json={"session_id": "nope", "message": "hi"}).status_code == 401
        assert client.post("/api/chat", json={"session_id": "nope", "message": "x" * 501}).status_code == 422
        assert client.post("/api/session", json={"customer_id": "CUS-9999"}).status_code == 404


class AgentWithoutCustomer:
    def ask(self, customer_id, session_id, text):
        raise UnknownCustomer(customer_id)


def test_chat_for_a_customer_missing_from_the_data_is_404(monkeypatch):
    monkeypatch.setattr(api.db, "connect", unreachable_atlas)
    with TestClient(api.app) as client:
        session_id = client.post("/api/session", json={"customer_id": "CUS-0001"}).json()["session_id"]
        api.app.state.agent = AgentWithoutCustomer()
        response = client.post("/api/chat", json={"session_id": session_id, "message": "hi"})
    assert response.status_code == 404
    assert "CUS-0001" in response.json()["detail"]
