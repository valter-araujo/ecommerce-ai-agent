"""The cart against a local Atlas: every line and the order in one transaction, or nothing.

Skipped unless LOCAL_ATLAS_URI is set (see tests/test_graph_local.py). Uses its own database.
"""

import os

import pytest
from pymongo import MongoClient

from copilot import db
from copilot.cart import CartCheckout, CartLine, SoldOutDuringCheckout
from copilot.checkout import LIVE_DEMO, Checkout, EventType, Shopper
from scripts.seed import load_seed_documents, upsert_all

URI = os.environ.get("LOCAL_ATLAS_URI")
pytestmark = pytest.mark.skipif(not URI, reason="LOCAL_ATLAS_URI not set")
DB = "retail_demo_cart_it"
ANA = Shopper("myonlineretail", "it-cart", "CUS-0020", "LATAM", "pt-BR")


@pytest.fixture
def database():
    client = MongoClient(URI, tz_aware=True)
    client.drop_database(DB)
    database = client[DB]
    for name in db.RETAIL_COLLECTIONS:
        upsert_all(database[name], load_seed_documents(name))
    database.create_collection(db.CHECKOUT_EVENTS)  # collections cannot be created inside a transaction
    yield database
    client.drop_database(DB)
    client.close()


def in_stock_lines(database, region: str, count: int) -> list[CartLine]:
    """The first products of the seed with at least two units of one variant in the region."""
    lines = []
    for row in database[db.INVENTORY].find({"region": region}).sort("_id", 1):
        if row["onHand"] - row["reserved"] < 2 or any(line.product_id == row["productId"] for line in lines):
            continue
        product = database[db.PRODUCTS].find_one({"_id": row["productId"]})
        variant = next(v for v in product["variants"] if v["sku"] == row["sku"])
        lines.append(CartLine(product["_id"], variant["color"], variant["size"], 2 if not lines else 1))
        if len(lines) == count:
            return lines
    raise AssertionError("seed has too few variants in stock")


def units(database, line: CartLine, region: str = "LATAM") -> int:
    product = database[db.PRODUCTS].find_one({"_id": line.product_id})
    sku = next(v["sku"] for v in product["variants"] if (v["color"], v["size"]) == (line.color, line.size))
    return sum(r["onHand"] - r["reserved"] for r in database[db.INVENTORY].find({"sku": sku, "region": region}))


def test_a_cart_takes_every_line_and_writes_one_order(database):
    lines = in_stock_lines(database, "LATAM", 3)
    before = [units(database, line) for line in lines]
    purchase = CartCheckout(Checkout(database)).buy(ANA, lines)
    order = database[db.ORDERS].find_one({"_id": purchase.order_id})
    assert order["source"] == LIVE_DEMO and len(order["items"]) == 3
    assert [item["qty"] for item in order["items"]] == [2, 1, 1]
    assert order["totals"]["currency"] == "BRL"
    assert [units(database, line) for line in lines] == [b - line.qty for b, line in zip(before, lines)]


def test_one_sold_out_line_writes_nothing_and_names_the_line(database):
    lines = in_stock_lines(database, "LATAM", 2)
    empty = lines[1]
    product = database[db.PRODUCTS].find_one({"_id": empty.product_id})
    sku = next(v["sku"] for v in product["variants"] if (v["color"], v["size"]) == (empty.color, empty.size))
    database[db.INVENTORY].update_many({"sku": sku, "region": "LATAM"}, {"$set": {"onHand": 0, "reserved": 0}})
    before = units(database, lines[0])

    purchase = CartCheckout(Checkout(database)).buy(ANA, lines)

    assert purchase.order is None and purchase.sold_out == [empty]
    assert units(database, lines[0]) == before
    assert database[db.ORDERS].count_documents({"source": LIVE_DEMO, "customerId": ANA.customer_id}) == 0
    steps = [e["type"] for e in database[db.CHECKOUT_EVENTS].find({"sessionId": ANA.session_id}).sort("at", 1)]
    assert steps == [EventType.TAPPED, EventType.SOLD_OUT]


def test_a_line_that_loses_its_units_inside_the_transaction_aborts_all_of_it(database):
    lines = in_stock_lines(database, "LATAM", 2)
    cart = CartCheckout(Checkout(database))
    offers = [cart.offer_for("LATAM", line) for line in lines]  # checked while both had units
    database[db.INVENTORY].update_one({"_id": offers[1].stock_id}, {"$set": {"onHand": 0, "reserved": 0}})
    before = units(database, lines[0])

    with pytest.raises(SoldOutDuringCheckout):
        cart.buy_once(ANA, lines, offers)

    assert units(database, lines[0]) == before  # the first line's update was rolled back
    assert database[db.ORDERS].count_documents({"source": LIVE_DEMO, "customerId": ANA.customer_id}) == 0


def test_cart_steps_are_funnel_events(database):
    line = in_stock_lines(database, "LATAM", 1)[0]
    cart = CartCheckout(Checkout(database))
    cart.record_step(EventType.ADDED_TO_CART, ANA, line)
    cart.record_step(EventType.ADDED_TO_CART, ANA, CartLine("PRD-9999", "red", "S"))  # not sold: ignored
    event = database[db.CHECKOUT_EVENTS].find_one({"sessionId": ANA.session_id})
    assert event["type"] == EventType.ADDED_TO_CART and event["productId"] == line.product_id
    assert database[db.CHECKOUT_EVENTS].count_documents({"sessionId": ANA.session_id}) == 1
