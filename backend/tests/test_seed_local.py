"""make seed against a local Atlas: a seeded document the generator dropped is removed, a live one stays.

Skipped unless LOCAL_ATLAS_URI is set (see tests/test_graph_local.py). Uses its own database.
"""

import os

import pytest
from pymongo import MongoClient

from copilot import db
from copilot.checkout import LIVE_DEMO
from scripts.seed import load_collection, load_seed_documents

URI = os.environ.get("LOCAL_ATLAS_URI")
pytestmark = pytest.mark.skipif(not URI, reason="LOCAL_ATLAS_URI not set")
DB = "retail_demo_seed_it"
NOT_LIVE = {"source": {"$ne": LIVE_DEMO}}


@pytest.fixture
def shipments():
    client = MongoClient(URI, tz_aware=True)
    client.drop_database(DB)
    yield client[DB][db.SHIPMENTS]
    client.drop_database(DB)
    client.close()


def test_seed_removes_stale_seeded_documents_and_keeps_the_live_ones(shipments):
    shipments.insert_many(
        [
            {"_id": "SHP-STALE", "region": "EU"},  # seeded by an older generator
            {"_id": "SHP-LIVE", "region": "EU", "source": LIVE_DEMO},  # created by the order-status Trigger
        ]
    )
    docs = load_seed_documents(db.SHIPMENTS)
    inserted, changed, same, removed = load_collection(shipments, docs, NOT_LIVE)
    assert (inserted, removed) == (len(docs), 1)
    assert shipments.find_one({"_id": "SHP-LIVE"}) and not shipments.find_one({"_id": "SHP-STALE"})
    assert load_collection(shipments, docs, NOT_LIVE) == (0, 0, len(docs), 0)


def test_seed_replaces_a_document_whose_region_changed(shipments):
    docs = load_seed_documents(db.SHIPMENTS)
    moved = {**docs[0], "region": "APAC" if docs[0]["region"] != "APAC" else "EU"}
    shipments.insert_one(moved)  # same _id, the region an older generator gave it
    inserted, changed, same, removed = load_collection(shipments, docs, NOT_LIVE)
    assert (inserted, removed) == (len(docs), 1)
    assert shipments.find_one({"_id": docs[0]["_id"]})["region"] == docs[0]["region"]
