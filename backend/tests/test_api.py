"""Health endpoint reports Atlas reachability without crashing."""

from fastapi.testclient import TestClient
from pydantic import SecretStr

from copilot import api


def test_health_is_503_when_atlas_is_unreachable(monkeypatch):
    monkeypatch.setenv("MONGODB_URI", "mongodb://127.0.0.1:1/?serverSelectionTimeoutMS=200")
    real_connect = api.db.connect
    monkeypatch.setattr(api.db, "connect", lambda uri, role: real_connect(SecretStr(
        "mongodb://127.0.0.1:1/?serverSelectionTimeoutMS=200"), role))
    with TestClient(api.app) as client:
        response = client.get("/api/health")
    assert response.status_code == 503
    assert response.json()["status"] == "degraded"
