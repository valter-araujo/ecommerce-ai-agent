"""«Avise-me», reports, favorites and the restock on stage against a local Atlas, and the reset that clears them.

Skipped unless LOCAL_ATLAS_URI is set (see tests/test_graph_local.py). Uses its own database.
"""

import os

import pytest
from pymongo import MongoClient

from copilot import db
from copilot.checkout import Shopper
from copilot.demo_reset import reset_demo
from copilot.favorites import Favorites
from copilot.store_feedback import NoticeChannel, ReportReason, RestockRequest, StoreFeedback
from scripts.restock import restock
from scripts.seed import load_seed_documents, upsert_all

URI = os.environ.get("LOCAL_ATLAS_URI")
pytestmark = pytest.mark.skipif(not URI, reason="LOCAL_ATLAS_URI not set")
DB = "retail_demo_feedback_it"
CARLA = Shopper("myonlineretail", "it-carla", "CUS-0001", "EU", "pt-BR")
JEANS = "PRD-0004"  # sold out everywhere in the seed


@pytest.fixture
def database():
    client = MongoClient(URI, tz_aware=True)
    client.drop_database(DB)
    database = client[DB]
    for name in db.RETAIL_COLLECTIONS:
        upsert_all(database[name], load_seed_documents(name))
    yield database
    client.drop_database(DB)
    client.close()


def first_variant(feedback: StoreFeedback):
    product = feedback.product(JEANS)
    variant = product["variants"][0]
    return feedback.variant(JEANS, variant["color"], variant["size"])


def test_asking_twice_keeps_one_request_and_cancel_removes_it(database):
    feedback = StoreFeedback(database)
    variant = first_variant(feedback)
    feedback.ask_restock(CARLA, RestockRequest(variant, NoticeChannel.MIRA))
    feedback.ask_restock(CARLA, RestockRequest(variant, NoticeChannel.WHATSAPP, "34600111222"))
    waiting = feedback.waiting(CARLA, JEANS)
    assert len(waiting) == 1 and waiting[0]["channel"] == "whatsapp"
    assert feedback.cancel_restock(CARLA, variant.sku) and feedback.waiting(CARLA, JEANS) == []


def test_restock_on_stage_fills_only_the_region_warehouse(database):
    assert restock(database, JEANS, "EU", 5) > 0
    rows = list(database[db.INVENTORY].find({"productId": JEANS, "region": "EU"}))
    by_warehouse = {row["warehouse"]: row["onHand"] - row["reserved"] for row in rows}
    assert by_warehouse["WH-EU-MAD"] == 5 and all(units == 0 for w, units in by_warehouse.items() if w != "WH-EU-MAD")


def test_the_reset_clears_requests_and_reports_and_sells_out_again(database):
    feedback = StoreFeedback(database)
    feedback.ask_restock(CARLA, RestockRequest(first_variant(feedback), NoticeChannel.MIRA))
    feedback.report(CARLA, "PRD-0001", ReportReason.PRICE, "Preço diferente no carrinho")
    restock(database, JEANS, "EU", 5)
    result = reset_demo(database)
    assert result.feedback_removed == 2
    assert database[db.RESTOCK_REQUESTS].count_documents({}) == database[db.PRODUCT_REPORTS].count_documents({}) == 0
    assert all(row["onHand"] == row["reserved"] for row in database[db.INVENTORY].find({"productId": JEANS}))


def test_restock_on_stage_fills_only_the_variants_shoppers_asked_for(database):
    feedback = StoreFeedback(database)
    variant = first_variant(feedback)
    feedback.ask_restock(CARLA, RestockRequest(variant, NoticeChannel.MIRA))
    assert restock(database, JEANS, "EU", 5) == 1
    filled = [row["sku"] for row in database[db.INVENTORY].find({"productId": JEANS, "onHand": {"$gt": 0}})]
    assert filled == [variant.sku]


def test_saving_a_favorite_twice_keeps_one_and_reset_removes_it(database):
    favorites = Favorites(database)
    favorites.save(CARLA, JEANS)
    favorites.save(CARLA, JEANS)
    assert [doc["productId"] for doc in favorites.listed(CARLA)] == [JEANS]
    reset_demo(database)
    assert favorites.listed(CARLA) == []
    favorites.save(CARLA, JEANS)
    assert favorites.remove(CARLA, JEANS) and not favorites.remove(CARLA, JEANS)
