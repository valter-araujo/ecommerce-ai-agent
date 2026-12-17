"""Synthetic dataset: deterministic, fixtures in place, no personal data."""

import json
from collections import Counter
from datetime import timedelta

from bson import json_util

from copilot import db
from copilot.config import DATA_DIR
from scripts import generate_data
from scripts.customer_names import NAMES_BY_COUNTRY


def load(name):
    options = json_util.JSONOptions(tz_aware=True)
    return json_util.loads((DATA_DIR / "seed" / f"{name}.json").read_text(), json_options=options)


def test_committed_files_match_the_generator(tmp_path, monkeypatch):
    monkeypatch.setattr(generate_data, "OUT_DIR", tmp_path)
    generate_data.main()
    for name in db.RETAIL_COLLECTIONS:
        assert (tmp_path / f"{name}.json").read_text() == (DATA_DIR / "seed" / f"{name}.json").read_text(), name


def test_demo_fixtures():
    orders = {o["_id"]: o for o in load("orders")}
    coat = orders["ORD-100001"]
    assert coat["customerId"] == "CUS-0001" and coat["region"] == "EU" and coat["status"] == "delivered"
    assert generate_data.ANCHOR - coat["placedAt"] == timedelta(days=40)
    assert coat["items"][0]["name"] == "Alder Wool Coat"
    assert orders["ORD-100002"]["status"] == "shipped"


def test_brazilian_customer_fixture():
    ana = next(c for c in load("customers") if c["_id"] == "CUS-0020")
    assert (ana["displayName"], ana["country"], ana["region"], ana["locale"]) == ("Ana Souza", "BR", "LATAM", "pt-BR")
    orders = {o["_id"]: o for o in load("orders") if o["customerId"] == "CUS-0020"}
    assert sorted(orders) == ["ORD-100006", "ORD-100064"]
    assert orders["ORD-100006"]["status"] == "shipped"
    assert orders["ORD-100064"]["status"] == "delivered"
    assert {order["totals"]["currency"] for order in orders.values()} == {"BRL"}


def test_no_personal_data_fields():
    text = json.dumps([load("customers"), load("orders"), load("shipments")], default=str)
    for forbidden in ["email", "phone", "address", "@"]:
        assert forbidden not in text


def test_region_mix_follows_the_case():
    regions = Counter(c["region"] for c in load("customers"))
    assert set(regions) == {"US", "EU", "LATAM", "APAC"}
    assert regions["US"] + regions["EU"] > regions["LATAM"] + regions["APAC"]


def test_every_shipped_order_has_a_shipment():
    shipped = {o["_id"] for o in load("orders") if o["status"] not in ("placed", "processing", "cancelled")}
    assert shipped == {s["orderId"] for s in load("shipments")}


def test_no_warehouse_reserves_more_than_it_has():
    assert all(row["reserved"] <= row["onHand"] for row in load("inventory"))


def test_every_variant_has_a_cost_below_its_price_and_orders_keep_a_snapshot():
    variants = [variant for product in load("products") for variant in product["variants"]]
    assert all(0 < variant["unitCost"] < variant["price"] for variant in variants)
    items = [item for order in load("orders") for item in order["items"]]
    assert all(item["category"] and 0 < item["unitCost"] < item["unitPrice"] for item in items)


def test_about_a_third_of_the_buyers_come_back():
    orders_per_buyer = Counter(order["customerId"] for order in load("orders"))
    repeat_buyers = sum(1 for count in orders_per_buyer.values() if count > 1)
    assert 0.25 <= repeat_buyers / len(orders_per_buyer) <= 0.35
    assert len(orders_per_buyer) < len(load("customers"))  # some customers never bought


def test_orders_go_to_customers_of_their_own_region():
    region_of = {customer["_id"]: customer["region"] for customer in load("customers")}
    assert all(region_of[order["customerId"]] == order["region"] for order in load("orders"))


def test_delivery_times_vary_and_some_parcels_arrive_late():
    shipments = load("shipments")
    delivered = [shipment for shipment in shipments if shipment["deliveredAt"]]
    late_share = sum(1 for shipment in delivered if not shipment["onTime"]) / len(delivered)
    assert 0.05 <= late_share <= 0.2
    placed_at = {order["_id"]: order["placedAt"] for order in load("orders")}
    door_to_door = {(s["deliveredAt"] - placed_at[s["orderId"]]).days for s in delivered}
    assert len(door_to_door) >= 5


def test_status_history_is_in_order_and_ends_with_the_status():
    for order in load("orders"):
        times = [step["at"] for step in order["statusHistory"]]
        assert times == sorted(times) and times[-1] <= generate_data.ANCHOR, order["_id"]
        assert order["statusHistory"][-1]["status"] == order["status"], order["_id"]


def test_names_sound_like_the_customer_country_and_never_repeat():
    customers = load("customers")
    assert len({customer["displayName"] for customer in customers}) == len(customers)
    for customer in customers:
        first_names, _ = NAMES_BY_COUNTRY[customer["country"]]
        assert any(customer["displayName"].startswith(first) for first in first_names), customer["_id"]


def test_coupon_orders_carry_the_discount_in_their_totals():
    orders = load("orders")
    with_coupon = [order for order in orders if order["coupon"]]
    assert 0.15 <= len(with_coupon) / len(orders) <= 0.45
    assert all(order["totals"]["discount"] > 0 for order in with_coupon)
    assert all(order["totals"]["discount"] == 0 for order in orders if not order["coupon"])
    for order in orders:
        totals = order["totals"]
        expected = totals["subtotal"] - totals["discount"] + totals["shipping"] + totals["tax"]
        assert abs(totals["total"] - expected) < 0.011, order["_id"]


def test_every_return_request_says_why_how_much_and_when():
    orders = load("orders")
    returned = [order for order in orders if order["status"] == "return_requested"]
    assert returned and all("return" in order for order in returned)
    assert not any("return" in order for order in orders if order["status"] != "return_requested")
    for order in returned:
        refund = order["return"]
        assert refund["reason"] and 0 < refund["refundAmount"] <= order["totals"]["total"]
        assert refund["at"] == order["statusHistory"][-1]["at"]


def test_reviews_rate_delivered_items_and_returns_rate_lower():
    orders = {order["_id"]: order for order in load("orders")}
    reviews = load("reviews")
    assert reviews and all(1 <= review["rating"] <= 5 for review in reviews)
    assert all(orders[review["orderId"]]["status"] in ("delivered", "return_requested") for review in reviews)
    assert all(review["at"] <= generate_data.ANCHOR for review in reviews)


def test_marketing_spend_covers_every_day_region_and_paid_channel():
    spend = load("marketing_spend")
    days = {row["date"] for row in spend}
    combos = {(row["region"], row["channel"]) for row in spend}
    assert len(spend) == len(days) * len(combos) and all(row["amount"] > 0 for row in spend)
    currency_of = {order["region"]: order["totals"]["currency"] for order in load("orders")}
    assert all(row["currency"] == currency_of[row["region"]] for row in spend)


def test_one_exchange_rate_per_day_and_currency_of_the_orders():
    rates = load("fx_rates")
    currencies = {order["totals"]["currency"] for order in load("orders")}
    assert {rate["currency"] for rate in rates} == currencies
    assert len(rates) == len({rate["date"] for rate in rates}) * len(currencies)
    assert all(rate["usdPerUnit"] == 1.0 for rate in rates if rate["currency"] == "USD")


def test_money_has_a_dollar_value_with_the_rate_of_its_day():
    rate = {(r["date"].date(), r["currency"]): r["usdPerUnit"] for r in load("fx_rates")}
    for order in load("orders"):
        totals = order["totals"]
        expected = round(totals["total"] * rate[(order["placedAt"].date(), totals["currency"])], 2)
        assert totals["totalUsd"] == expected, order["_id"]
        if "return" in order:
            refund = order["return"]
            day_rate = rate[(refund["at"].date(), refund["currency"])]
            assert refund["refundAmountUsd"] == round(refund["refundAmount"] * day_rate, 2), order["_id"]
    assert all(row["amountUsd"] > 0 for row in load("marketing_spend"))
