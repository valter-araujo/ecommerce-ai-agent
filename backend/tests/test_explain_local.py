"""Execution plans of the order tool against a local Atlas (mongodb-atlas-local image).

Skipped unless LOCAL_ATLAS_URI is set (see tests/test_graph_local.py). Uses its own
database (retail_demo_explain) and drops it first.
"""

import os

import pytest
from pymongo import MongoClient

from copilot import db
from copilot.config import DEFAULT_TENANT_ID
from copilot.indexes import REGULAR_INDEXES
from scripts.create_indexes import create_regular
from scripts.explain_queries import agent_reads_without_index, demo_customer, explain_all, order_tool_reads
from scripts.seed import load_seed_documents, upsert_all

URI = os.environ.get("LOCAL_ATLAS_URI")
pytestmark = pytest.mark.skipif(not URI, reason="LOCAL_ATLAS_URI not set")
DB = "retail_demo_explain"


@pytest.fixture(scope="module")
def database():
    client = MongoClient(URI, tz_aware=True)
    client.drop_database(DB)
    database = client[DB]
    for name in (db.CUSTOMERS, db.ORDERS, db.SHIPMENTS):
        upsert_all(database[name], load_seed_documents(name))
    create_regular(database, REGULAR_INDEXES)
    yield database
    client.close()


def test_every_order_tool_read_uses_an_index(database):
    plans = explain_all(order_tool_reads(database, demo_customer(database, DEFAULT_TENANT_ID)))

    assert agent_reads_without_index(plans) == []
    contrast = next(plan for read, plan in plans if not read.made_by_agent)
    latest = plans[0][1]
    assert contrast.stage == "COLLSCAN" and contrast.docs_examined > latest.docs_examined
    for read, plan in plans:
        print(f"{read.label}: {plan.describe()}")
