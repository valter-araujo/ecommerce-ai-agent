"""Change streams against a local Atlas: a purchase reaches the feed, order and stock.

Skipped unless LOCAL_ATLAS_URI is set (see tests/test_graph_local.py).
"""

import os
import time

import pytest
from pymongo import MongoClient

from copilot import db
from copilot.checkout import Checkout, Shopper
from copilot.live import Kind, LiveFeed
from scripts.seed import load_seed_documents, upsert_all

URI = os.environ.get("LOCAL_ATLAS_URI")
pytestmark = pytest.mark.skipif(not URI, reason="LOCAL_ATLAS_URI not set")
DB = "retail_demo_live_it"
ANA = Shopper("myonlineretail", "it-live", "CUS-0020", "LATAM", "pt-BR")
WAIT_SECONDS = 10


def wait_for(events: list, count: int) -> None:
    deadline = time.monotonic() + WAIT_SECONDS
    while len(events) < count and time.monotonic() < deadline:
        time.sleep(0.1)


def test_a_purchase_reaches_the_projector_feed():
    client = MongoClient(URI, tz_aware=True)
    client.drop_database(DB)
    database = client[DB]
    for name in (db.PRODUCTS, db.INVENTORY):
        upsert_all(database[name], load_seed_documents(name))
    database.create_collection(db.ORDERS)
    database.create_collection(db.CHECKOUT_EVENTS)
    feed = LiveFeed(database)
    seen = []
    feed.subscribe(seen.append)
    feed.start()
    try:
        deadline = time.monotonic() + WAIT_SECONDS
        while not feed.status()["connected"] and time.monotonic() < deadline:
            time.sleep(0.1)
        checkout = Checkout(database)
        purchase = checkout.buy(ANA, checkout.offer("LATAM"))
        wait_for(seen, 2)
    finally:
        feed.stop()
        client.drop_database(DB)
        client.close()
    by_kind = {event["kind"]: event for event in seen}
    assert by_kind[Kind.ORDER_PLACED]["order_id"] == purchase.order_id
    assert (by_kind[Kind.STOCK]["before"], by_kind[Kind.STOCK]["available"]) == (2, 1)
    assert by_kind[Kind.STOCK]["atlas_to_api_ms"] is not None
