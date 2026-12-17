"""The store window against a local Atlas: the window opens on the shopper's categories.

Skipped unless LOCAL_ATLAS_URI is set (see tests/test_graph_local.py). Uses its own database.
"""

import os

import pytest
from pymongo import MongoClient

from copilot import db
from copilot.store import StoreQuery, StoreWindow
from scripts.seed import load_seed_documents, upsert_all

URI = os.environ.get("LOCAL_ATLAS_URI")
pytestmark = pytest.mark.skipif(not URI, reason="LOCAL_ATLAS_URI not set")
DB = "retail_demo_store_it"
TENANT = "myonlineretail"


@pytest.fixture
def window():
    client = MongoClient(URI, tz_aware=True)
    client.drop_database(DB)
    for name in (db.PRODUCTS, db.INVENTORY, db.ORDERS):
        upsert_all(client[DB][name], load_seed_documents(name))
    yield StoreWindow(client[DB], embed_query=None)
    client.drop_database(DB)
    client.close()


def test_the_shoppers_categories_come_from_their_orders(window):
    seeded = [o for o in load_seed_documents(db.ORDERS) if o["customerId"] == "CUS-0020" and o["status"] != "cancelled"]
    expected = {item["category"] for order in seeded for item in order["items"]}
    assert set(window.bought_categories(TENANT, "CUS-0020")) == expected


def test_the_window_without_words_opens_on_the_preferred_categories(window):
    answer = window.search(StoreQuery(TENANT, "LATAM", "", prefer=("footwear", "tops")))
    categories = [card.category for card in answer.cards]
    first_other = next(i for i, c in enumerate(categories) if c not in ("footwear", "tops"))
    assert set(categories[:first_other]) == {"footwear", "tops"} and categories[0] == "footwear"
    assert "footwear" not in categories[first_other:] and "tops" not in categories[first_other:]
