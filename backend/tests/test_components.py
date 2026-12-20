"""Which component is down, and why: the board, the reasons, /api/health and the 503 bodies."""

import logging
import time
from datetime import UTC, datetime, timedelta

import httpx
import openai
from fastapi.testclient import TestClient
from prometheus_client import CollectorRegistry
from pymongo.errors import AutoReconnect, ConfigurationError, OperationFailure, ServerSelectionTimeoutError

from copilot import api
from copilot.components import Component, ComponentBoard, atlas_reason, record_ping
from copilot.metrics import ComponentMetrics
from tests.test_api import CUSTOMER_CODE, settings_with_codes, start, unreachable_atlas

T0 = datetime(2026, 12, 20, 18, 0, tzinfo=UTC)


class Clock:
    def __init__(self):
        self.now = T0

    def __call__(self) -> datetime:
        return self.now


def test_each_atlas_failure_names_its_cause():
    assert "DNS" in atlas_reason(ConfigurationError("The DNS query name does not exist"))
    assert "authentication" in atlas_reason(OperationFailure("bad auth", code=18))
    assert "paused" in atlas_reason(ServerSelectionTimeoutError("host:27017: timed out, Timeout: 15.0s"))
    assert "refused" in atlas_reason(ServerSelectionTimeoutError("host:27017: [Errno 111] Connection refused"))
    assert "connection lost" in atlas_reason(AutoReconnect("operation cancelled"))


def test_the_log_says_down_once_and_up_with_the_outage_length(caplog):
    clock = Clock()
    board = ComponentBoard(clock=clock)
    caplog.set_level(logging.INFO, logger="copilot.components")
    record_ping(board, None)
    record_ping(board, ServerSelectionTimeoutError("timed out"))
    record_ping(board, ServerSelectionTimeoutError("timed out"))  # same cause: no second line
    clock.now = T0 + timedelta(seconds=30)
    record_ping(board, AutoReconnect("operation cancelled"))  # new cause: one line, the outage start is kept
    clock.now = T0 + timedelta(seconds=90)
    record_ping(board, None)
    lines = [record.getMessage() for record in caplog.records]
    assert sum("COMPONENT DOWN MongoDB Atlas" in line for line in lines) == 2
    assert "COMPONENT UP MongoDB Atlas (database) again, 90 s after it was seen down" in lines


def test_the_gauge_follows_the_board():
    registry = CollectorRegistry()
    gauge = ComponentMetrics(registry)
    board = ComponentBoard(on_change=lambda component, up: gauge.record(component.value, up))
    board.mark_down(Component.ATLAS, "paused")
    assert registry.get_sample_value("retail_component_up", {"component": "atlas"}) == 0
    board.mark_up(Component.ATLAS)
    assert registry.get_sample_value("retail_component_up", {"component": "atlas"}) == 1


def test_health_answers_at_once_and_names_the_component(monkeypatch):
    monkeypatch.setattr(api.db, "connect", unreachable_atlas)
    monkeypatch.setattr(api, "get_settings", settings_with_codes)
    with TestClient(api.app) as client:
        started = time.perf_counter()
        response = client.get("/api/health")
        elapsed = time.perf_counter() - started
    body = response.json()
    assert response.status_code == 503 and elapsed < 1
    assert body["components"]["atlas"]["state"] == "down"
    assert body["components"]["agent"]["reason"] == "waits for atlas"
    assert body["components"]["api"]["state"] == "up"


class LlmDownAgent:
    def ask(self, customer_id, session_id, text, locale, role, visitor_id=None, channel="web"):
        raise openai.APIConnectionError(request=httpx.Request("POST", "https://api.openai.com/v1/chat/completions"))


class AtlasDownAgent:
    def ask(self, customer_id, session_id, text, locale, role, visitor_id=None, channel="web"):
        raise ServerSelectionTimeoutError("host:27017: timed out, Timeout: 15.0s")


def chat_once(monkeypatch, agent) -> tuple[httpx.Response, dict]:
    """One chat turn with this agent, then /api/health as it stands after the turn."""
    monkeypatch.setattr(api.db, "connect", unreachable_atlas)
    monkeypatch.setattr(api, "get_settings", settings_with_codes)
    with TestClient(api.app) as client:
        api.app.state.agent = agent
        session = start(client, CUSTOMER_CODE).json()
        response = client.post("/api/chat", json={"session_id": session["session_id"], "message": "hi"})
        health = client.get("/api/health").json()
    return response, health


def test_a_failed_llm_call_is_503_naming_the_llm(monkeypatch):
    response, health = chat_once(monkeypatch, LlmDownAgent())
    assert response.status_code == 503
    assert response.json()["component"] == "llm"
    assert health["components"]["llm"]["state"] == "down"


def test_atlas_down_during_a_request_is_503_naming_atlas(monkeypatch):
    response, _ = chat_once(monkeypatch, AtlasDownAgent())
    assert response.status_code == 503
    assert response.json()["component"] == "atlas"
    assert "paused" in response.json()["detail"]
