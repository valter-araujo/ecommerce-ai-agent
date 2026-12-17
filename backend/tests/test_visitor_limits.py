"""The open store: a plain /loja link starts a visit; per-IP windows and daily budgets cap the cost."""

from fastapi.testclient import TestClient

from copilot import api
from copilot.store import Mode
from copilot.visitor_limits import DailyBudget, Window, client_ip
from tests.test_api import FakeCart, FakeCheckout, checkout_cart, settings_with_codes, unreachable_atlas
from tests.test_store import FakeStore


def visit(client, ip="203.0.113.7"):
    body = {"customer_id": api.GUEST_ID}
    return client.post("/api/session", json=body, headers={"x-forwarded-for": f"{ip}, 172.18.0.3"})


def open_client(monkeypatch, **overrides):
    monkeypatch.setattr(api.db, "connect", unreachable_atlas)
    monkeypatch.setattr(api, "get_settings", lambda: settings_with_codes().model_copy(update=overrides))
    return TestClient(api.app)


def test_a_window_counts_per_key_and_forgets_after_its_time():
    window = Window(limit=2, seconds=60)
    assert window.allow("a", 0) and window.allow("a", 1) and not window.allow("a", 2)
    assert window.allow("b", 2) and window.allow("a", 61)


def test_a_daily_budget_starts_again_each_day():
    budget = DailyBudget(limit=1)
    assert budget.spend("2026-12-23") and not budget.spend("2026-12-23") and budget.spend("2026-12-24")


def test_the_client_is_the_first_forwarded_address():
    assert client_ip("203.0.113.7, 172.18.0.3", "172.18.0.2") == "203.0.113.7"
    assert client_ip(None, "10.0.0.1") == "10.0.0.1"


def test_the_plain_link_opens_a_customer_visit_and_reloads_are_capped(monkeypatch):
    with open_client(monkeypatch) as client:
        api.app.state.visitor_limits.sessions = Window(limit=2, seconds=3600)
        first = visit(client).json()
        assert first["role"] == "customer" and first["customer"]["id"] == api.GUEST_ID
        assert visit(client).status_code == 200 and visit(client).status_code == 429
        assert visit(client, ip="198.51.100.9").status_code == 200  # another phone


def test_a_closed_store_still_wants_the_code(monkeypatch):
    with open_client(monkeypatch, store_open=False) as client:
        assert visit(client).status_code == 403


def test_over_the_daily_budget_meaning_searches_fall_back_to_words(monkeypatch):
    with open_client(monkeypatch) as client:
        store = FakeStore()
        api.app.state.store = store
        api.app.state.visitor_limits.meaning_searches = DailyBudget(limit=1)
        session_id = visit(client).json()["session_id"]
        for _ in range(2):
            client.get("/api/store/search", params={"session_id": session_id, "q": "rain", "mode": "smart"})
    assert [query.mode for query in store.queries] == [Mode.SMART, Mode.EXACT]


def test_a_visitor_buys_within_the_address_limit_or_not_at_all(monkeypatch):
    monkeypatch.setattr(api, "CartCheckout", FakeCart)
    with open_client(monkeypatch) as client:
        api.app.state.checkout = FakeCheckout(units=5)
        api.app.state.visitor_limits.purchases = Window(limit=1, seconds=86400)
        session_id = visit(client).json()["session_id"]
        client.post("/api/session/sign-in", json={"session_id": session_id, "customer_id": "CUS-0001"})
        headers = {"x-forwarded-for": "203.0.113.7"}
        body = {"session_id": session_id, "lines": [{"product_id": "PRD-0001", "color": "navy", "size": "M"}]}
        assert client.post("/api/store/checkout", json=body, headers=headers).json()["status"] == "placed"
        assert client.post("/api/store/checkout", json=body, headers=headers).status_code == 429
    with open_client(monkeypatch, store_open_purchases=False) as client:
        api.app.state.checkout = FakeCheckout(units=5)
        session_id = visit(client).json()["session_id"]
        client.post("/api/session/sign-in", json={"session_id": session_id, "customer_id": "CUS-0001"})
        assert checkout_cart(client, session_id, "PRD-0001").status_code == 403
