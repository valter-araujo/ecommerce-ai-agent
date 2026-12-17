"""The live purchase against a local Atlas: one transaction, never oversold, reset to the seed.

Skipped unless LOCAL_ATLAS_URI is set (see tests/test_graph_local.py). Uses its own database.
"""

import os
from concurrent.futures import ThreadPoolExecutor

import pytest
from pymongo import MongoClient

from copilot import db
from copilot.checkout import LIVE_DEMO, OFFER_SKU, Checkout, EventType, Shopper
from copilot.demo_reset import DEMO_ORDER_ID, live_purchase_count, reset_demo
from scripts.seed import load_seed_documents, upsert_all

URI = os.environ.get("LOCAL_ATLAS_URI")
pytestmark = pytest.mark.skipif(not URI, reason="LOCAL_ATLAS_URI not set")
DB = "retail_demo_checkout_it"
ANA = Shopper("myonlineretail", "it-ana", "CUS-0020", "LATAM", "pt-BR")
SAO_STOCK = f"{OFFER_SKU}@WH-LATAM-SAO"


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


def stock(database) -> dict:
    return database[db.INVENTORY].find_one({"_id": SAO_STOCK})


def test_buying_takes_one_unit_and_writes_the_order_together(database):
    checkout = Checkout(database)
    before = stock(database)
    purchase = checkout.buy(ANA, checkout.offer("LATAM"))
    assert stock(database)["onHand"] == before["onHand"] - 1
    order = database[db.ORDERS].find_one({"_id": purchase.order_id})
    assert order["source"] == LIVE_DEMO and order["customerId"] == "CUS-0020"
    assert purchase.offer.available == before["onHand"] - before["reserved"] - 1


def test_the_last_unit_is_sold_once_even_with_two_phones_at_the_same_time(database):
    checkout = Checkout(database)
    available = stock(database)["onHand"] - stock(database)["reserved"]
    shoppers = [Shopper(ANA.tenant, f"it-{n}", ANA.customer_id, ANA.region, ANA.locale) for n in range(available + 3)]
    with ThreadPoolExecutor(max_workers=len(shoppers)) as pool:
        purchases = list(pool.map(lambda s: checkout.buy(s, checkout.offer("LATAM")), shoppers))
    placed = [p for p in purchases if p.order_id]
    assert len(placed) == available
    assert stock(database)["onHand"] - stock(database)["reserved"] == 0
    assert database[db.ORDERS].count_documents({"source": LIVE_DEMO}) == available


def test_sold_out_writes_no_order_and_records_the_lost_sale(database):
    database[db.INVENTORY].update_one({"_id": SAO_STOCK}, {"$set": {"onHand": 0, "reserved": 0}})
    checkout = Checkout(database)
    purchase = checkout.buy(ANA, checkout.offer("LATAM"))
    assert purchase.order_id is None
    assert database[db.ORDERS].count_documents({"source": LIVE_DEMO}) == 0
    steps = [e["type"] for e in database[db.CHECKOUT_EVENTS].find({"sessionId": ANA.session_id}).sort("at", 1)]
    assert steps == [EventType.TAPPED, EventType.SOLD_OUT]


def test_stock_reset_removes_only_live_purchases(database):
    checkout = Checkout(database)
    purchase = checkout.buy(ANA, checkout.offer("LATAM"))
    database[db.SHIPMENTS].insert_one({"_id": "SHP-LIVE", "orderId": purchase.order_id})
    seeded_orders = len(load_seed_documents(db.ORDERS))
    assert live_purchase_count(database) == 1
    result = reset_demo(database)
    assert (result.purchases_removed, result.shipments_removed, result.events_removed) == (1, 1, 2)
    assert result.demo_order_id == DEMO_ORDER_ID and live_purchase_count(database) == 0
    assert database[db.ORDERS].count_documents({}) == seeded_orders + 1  # + the rehearsal order, back at placed
    live = list(database[db.ORDERS].find({"source": LIVE_DEMO}, {"status": 1}))
    assert live == [{"_id": DEMO_ORDER_ID, "status": "placed"}]
    seeded = next(row for row in load_seed_documents(db.INVENTORY) if row["_id"] == SAO_STOCK)
    assert stock(database)["onHand"] == seeded["onHand"]


def test_stock_reset_puts_a_moved_rehearsal_order_back_at_placed(database):
    reset_demo(database)
    database[db.ORDERS].update_one({"_id": DEMO_ORDER_ID}, {"$set": {"status": "delivered"}})
    database[db.SHIPMENTS].insert_one({"_id": "SHP-199001", "orderId": DEMO_ORDER_ID, "source": LIVE_DEMO})

    reset_demo(database)

    assert database[db.ORDERS].find_one({"_id": DEMO_ORDER_ID})["status"] == "placed"
    assert database[db.SHIPMENTS].find_one({"_id": "SHP-199001"}) is None
