"""Live purchase documents and the synthetic funnel (no Atlas)."""

from collections import Counter
from dataclasses import replace
from datetime import datetime, timezone

from copilot.checkout import (
    LIVE_DEMO,
    LOW_STOCK_AT,
    SYNTHETIC,
    EventType,
    Offer,
    Shopper,
    event_document,
    offer_from,
    order_document,
    placed_event_document,
)
from copilot.pricing import order_totals
from scripts.channel_daily import build_channel_daily
from scripts.seed import load_seed_documents
from scripts.synthetic_checkout import CART_RATE, CHANNELS, CONVERSION, synthetic_checkout_events

NOW = datetime(2026, 12, 23, 17, 0, tzinfo=timezone.utc)
ANA = Shopper("myonlineretail", "s1", "CUS-0020", "LATAM", "pt-BR")
COAT = Offer("PRD-0001", "Alder Wool Coat", "PRD-0001-NVY-M", "navy", "M", 1145.90, "BRL", "WH-LATAM-SAO", 2)


def test_a_live_order_has_the_seed_shape_and_what_the_status_trigger_needs():
    order = order_document("ORD-512345", replace(ANA, location="BR"), COAT, NOW)
    seeded = load_seed_documents("orders")[0]
    assert set(seeded) <= set(order)
    assert order["source"] == LIVE_DEMO and order["status"] == "placed"
    assert order["updatedAt"] == order["placedAt"] == NOW
    assert order["statusHistory"] == [{"status": "placed", "at": NOW}]
    assert order["totals"]["currency"] == "BRL" and order["totals"]["total"] == round(1145.90 * 1.1, 2)


def test_a_funnel_step_carries_no_personal_text():
    event = event_document(EventType.VIEWED, ANA, COAT, NOW)
    assert set(event) == {
        "tenantId", "type", "sessionId", "customerId", "region", "locale", "productId", "sku", "warehouse",
        "channel", "utmSource", "at", "source",
    }  # fmt: skip


def test_the_placed_step_carries_the_order_value():
    order = order_document("ORD-512345", ANA, COAT, NOW)
    event = placed_event_document(ANA, COAT, order)
    assert (event["orderId"], event["value"], event["currency"]) == ("ORD-512345", order["totals"]["total"], "BRL")


def test_low_stock_starts_at_the_threshold():
    assert COAT.low_stock
    assert not Offer(**{**COAT.__dict__, "available": LOW_STOCK_AT + 1}).low_stock


def seeded_funnel() -> list[dict]:
    return synthetic_checkout_events(
        *(load_seed_documents(n) for n in ("customers", "products", "inventory", "orders"))
    )


def test_synthetic_funnel_converts_about_four_percent_and_matches_the_seeded_orders():
    events = seeded_funnel()
    orders = load_seed_documents("orders")
    sessions = {e["sessionId"] for e in events if e["type"] == EventType.VIEWED}
    bought = {e["sessionId"] for e in events if e["type"] == EventType.PLACED}
    assert len(bought) == len(orders)
    assert abs(len(bought) / len(sessions) - CONVERSION) < 0.002
    assert {e["orderId"] for e in events if e["type"] == EventType.PLACED} == {o["_id"] for o in orders}


def test_synthetic_funnel_is_marked_ordered_and_repeatable():
    events = seeded_funnel()
    assert {e["source"] for e in events} == {SYNTHETIC}
    assert len({e["_id"] for e in events}) == len(events)
    assert events == seeded_funnel()
    types = Counter(e["type"] for e in events)
    assert types[EventType.TAPPED] > types[EventType.PLACED] and types[EventType.SOLD_OUT] > 0
    by_session = {}
    for event in events:
        by_session.setdefault(event["sessionId"], []).append(event["at"])
    assert all(times == sorted(times) for times in by_session.values())


def test_a_live_order_keeps_the_category_and_cost_like_a_seeded_one():
    product = next(p for p in load_seed_documents("products") if p["_id"] == "PRD-0001")
    stock = {"sku": "PRD-0001-NVY-M", "warehouse": "WH-LATAM-SAO", "onHand": 2, "reserved": 0}
    item = order_document("ORD-512345", ANA, offer_from(product, stock, "BRL"), NOW)["items"][0]
    assert item["category"] == "outerwear" and 0 < item["unitCost"] < item["unitPrice"]


def test_a_coupon_comes_off_before_shipping_and_tax():

    totals = order_totals([{"unitPrice": 100.0, "qty": 1}], "EUR", discount_rate=0.1)
    assert (totals["discount"], totals["shipping"], totals["tax"], totals["total"]) == (10.0, 6.95, 9.0, 105.95)


def sessions_with(events: list[dict], event_type: str) -> set[str]:
    return {event["sessionId"] for event in events if event["type"] == event_type}


def test_synthetic_funnel_abandons_two_in_three_carts_and_every_session_has_a_channel():
    events = seeded_funnel()
    viewed, carted = sessions_with(events, EventType.VIEWED), sessions_with(events, EventType.ADDED_TO_CART)
    checkout, bought = sessions_with(events, EventType.CHECKOUT_STARTED), sessions_with(events, EventType.PLACED)
    assert bought <= checkout <= carted <= viewed
    assert abs(len(carted) / len(viewed) - CART_RATE) < 0.01
    assert 0.6 <= 1 - len(bought) / len(carted) <= 0.72
    assert all(e["channel"] in CHANNELS and e["utmSource"] for e in events)


def test_a_live_order_and_its_placed_step_carry_the_dollar_value():
    order = order_document("ORD-512345", ANA, COAT, NOW)
    assert order["totals"]["totalUsd"] == round(order["totals"]["total"] * 0.185, 2)
    assert placed_event_document(ANA, COAT, order)["valueUsd"] == order["totals"]["totalUsd"]


def test_channel_daily_adds_up_to_the_funnel_orders_and_spend():
    events = seeded_funnel()
    orders = load_seed_documents("orders")
    spend = load_seed_documents("marketing_spend")
    rows = build_channel_daily(events, orders, spend, "myonlineretail")
    assert sum(row["orders"] for row in rows) == len(orders)
    assert sum(row["sessions"] for row in rows) == len(sessions_with(events, EventType.VIEWED))
    assert abs(sum(row["spendUsd"] for row in rows) - sum(s["amountUsd"] for s in spend)) < 1
    customers_who_bought = {order["customerId"] for order in orders}
    assert sum(row["newCustomers"] for row in rows) == len(customers_who_bought)
    assert len({row["_id"] for row in rows}) == len(rows)


def test_channel_daily_revenue_leaves_out_the_cancelled_orders():
    events = seeded_funnel()
    orders = load_seed_documents("orders")
    rows = build_channel_daily(events, orders, load_seed_documents("marketing_spend"), "myonlineretail")
    kept = {order["_id"] for order in orders if order["status"] != "cancelled"}
    placed = [e for e in events if e["type"] == EventType.PLACED and e["orderId"] in kept]
    assert len(kept) < len(orders)
    assert abs(sum(row["revenueUsd"] for row in rows) - sum(e["valueUsd"] for e in placed)) < 1


def test_the_offer_shows_its_name_in_the_screen_language_and_the_order_keeps_the_catalog_name():
    product = next(p for p in load_seed_documents("products") if p["_id"] == "PRD-0001")
    stock = {"sku": "PRD-0001-NVY-M", "warehouse": "WH-LATAM-SAO", "onHand": 2, "reserved": 0}
    offer = offer_from(product, stock, "BRL")
    assert offer.view("pt-BR")["name"] == product["locales"]["pt"]["name"]
    assert offer.view("es")["name"] == product["locales"]["es"]["name"]
    assert offer.view("en")["name"] == product["name"]
    assert order_document("ORD-512345", ANA, offer, NOW)["items"][0]["name"] == product["name"]
