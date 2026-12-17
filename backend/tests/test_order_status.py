"""TRG-01: what the agent reads from an order the Atlas Trigger moved, and the demo order reset.

The Trigger Function itself is tested in atlas/triggers/advance_order_status.test.js.
The tests marked local need LOCAL_ATLAS_URI (see tests/test_graph_local.py).
"""

import os
from datetime import UTC, datetime

import pytest
from pymongo import MongoClient

from copilot import db
from copilot.graph.nodes import last_status_change
from copilot.indexes import REGULAR_INDEXES
from copilot.tools.orders_lookup import find_orders
from scripts.create_indexes import create_regular
from scripts.demo_order import DEMO_ORDER_ID, demo_order, reset_demo_order, shipment_id
from scripts.order_status import status_lines
from scripts.seed import load_seed_documents, upsert_all

URI = os.environ.get("LOCAL_ATLAS_URI")
local = pytest.mark.skipif(not URI, reason="LOCAL_ATLAS_URI not set")
DB = "retail_demo_order_status"
NOW = datetime(2026, 12, 18, 0, 50, tzinfo=UTC)
MOVED = datetime(2026, 12, 18, 0, 52, tzinfo=UTC)


def test_a_step_signed_by_the_trigger_is_shown_in_utc():
    order = {
        "statusHistory": [{"status": "placed", "at": NOW}, {"status": "shipped", "at": MOVED, "by": "atlas-trigger"}]
    }

    assert last_status_change(order) == ", status_changed=2026-12-18 00:52 UTC by atlas-trigger"


def test_seeded_orders_add_nothing_so_replay_keys_stay_the_same():
    assert last_status_change({"statusHistory": [{"status": "shipped", "at": MOVED}]}) == ""
    assert last_status_change({}) == ""


def test_demo_order_is_a_fresh_live_demo_order_of_the_template_customer():
    template = next(order for order in load_seed_documents(db.ORDERS) if order["_id"] == "ORD-100002")

    order = demo_order(template, NOW)

    assert order["_id"] == DEMO_ORDER_ID and shipment_id(DEMO_ORDER_ID) == "SHP-199001"
    assert (order["customerId"], order["items"]) == (template["customerId"], template["items"])
    assert (order["status"], order["source"], order["updatedAt"]) == ("placed", db.LIVE_DEMO, NOW)
    assert order["statusHistory"] == [{"status": "placed", "at": NOW}]


@pytest.fixture(scope="module")
def database():
    client = MongoClient(URI, tz_aware=True)
    client.drop_database(DB)
    database = client[DB]
    for name in (db.CUSTOMERS, db.ORDERS, db.SHIPMENTS):
        upsert_all(database[name], load_seed_documents(name))
    create_regular(database, REGULAR_INDEXES)
    yield database
    client.drop_database(DB)
    client.close()


@local
def test_reset_puts_the_order_back_at_placed_and_removes_its_shipment(database):
    reset_demo_order(database, NOW)
    database[db.ORDERS].update_one({"_id": DEMO_ORDER_ID}, {"$set": {"status": "shipped"}})
    database[db.SHIPMENTS].insert_one({"_id": shipment_id(DEMO_ORDER_ID), "source": db.LIVE_DEMO})

    reset_demo_order(database, NOW)

    assert database[db.ORDERS].find_one({"_id": DEMO_ORDER_ID})["status"] == "placed"
    assert database[db.SHIPMENTS].find_one({"_id": shipment_id(DEMO_ORDER_ID)}) is None


@local
def test_the_agent_reads_the_latest_step_the_trigger_wrote(database):
    reset_demo_order(database, NOW)
    step = {"status": "processing", "at": MOVED, "by": "atlas-trigger"}
    database[db.ORDERS].update_one(
        {"_id": DEMO_ORDER_ID}, {"$set": {"status": "processing", "updatedAt": MOVED}, "$push": {"statusHistory": step}}
    )
    customer = database[db.CUSTOMERS].find_one({"_id": "CUS-0001"})

    orders, _ = find_orders(database, customer, f"Where is {DEMO_ORDER_ID}?")

    assert orders[0]["status"] == "processing"
    assert orders[0]["statusHistory"] == [step]
    assert last_status_change(orders[0]).endswith("00:52 UTC by atlas-trigger")


@local
def test_the_trigger_query_uses_its_partial_index(database):
    query = {"source": db.LIVE_DEMO, "status": {"$in": ["placed", "processing", "shipped"]}, "updatedAt": {"$lte": NOW}}

    plan = database[db.ORDERS].find(query).explain()["queryPlanner"]["winningPlan"]

    assert "source_1_status_1_updatedAt_1" in str(plan)


@local
def test_status_lines_show_who_moved_the_order(database):
    reset_demo_order(database, NOW)
    step = {"status": "processing", "at": MOVED, "by": "atlas-trigger"}
    database[db.ORDERS].update_one(
        {"_id": DEMO_ORDER_ID}, {"$set": {"status": "processing"}, "$push": {"statusHistory": step}}
    )

    lines = status_lines(database, DEMO_ORDER_ID)

    assert lines[0] == f"{DEMO_ORDER_ID}: processing"
    assert lines[2].split() == ["00:52:00", "UTC", "processing", "atlas-trigger"]
    assert status_lines(database, "ORD-999999") == ["ORD-999999: not found"]
