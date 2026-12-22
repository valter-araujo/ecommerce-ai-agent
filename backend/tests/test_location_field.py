"""The location field (ISO country of the customer): new orders, the seed files and the Atlas backfill.

The backfill test runs against a local MongoDB (LOCAL_ATLAS_URI, as in tests/test_validation_local.py).
"""

import os
from dataclasses import replace
from datetime import UTC, datetime

import pytest
from pymongo import MongoClient

from copilot import db
from copilot.checkout import Shopper, order_document
from copilot.demo_reset import demo_order
from scripts.location_field import backfill, counts, undo
from scripts.seed import load_seed_documents
from tests.test_checkout import COAT

NOW = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)
ANA = Shopper("myonlineretail", "s1", "CUS-0020", "LATAM", "pt-BR")
URI = os.environ.get("LOCAL_ATLAS_URI")
TEST_DB = "retail_demo_location_it"


def test_a_new_order_carries_the_customers_country_as_location():
    order = order_document("ORD-512345", replace(ANA, location="BR"), COAT, NOW)
    assert order["location"] == "BR" and order["region"] == "LATAM"


def test_an_order_without_a_known_country_has_no_location_field():
    assert "location" not in order_document("ORD-512345", ANA, COAT, NOW)


def test_every_seeded_customer_and_order_has_the_customers_country():
    customers = load_seed_documents(db.CUSTOMERS)
    country = {customer["_id"]: customer["country"] for customer in customers}
    assert all(customer["location"] == customer["country"] for customer in customers)
    assert all(order["location"] == country[order["customerId"]] for order in load_seed_documents(db.ORDERS))


def test_the_rehearsal_order_keeps_its_location_on_reset():
    template = load_seed_documents(db.ORDERS)[0]
    assert demo_order(template, NOW)["location"] == template["location"]


@pytest.fixture
def database():
    client = MongoClient(URI, tz_aware=True)
    client.drop_database(TEST_DB)
    database = client[TEST_DB]
    database[db.CUSTOMERS].insert_many([{"_id": "C1", "country": "DE"}, {"_id": "C2", "country": "BR"}])
    database[db.ORDERS].insert_many(
        [{"_id": "O1", "customerId": "C1"}, {"_id": "O2", "customerId": "C2"}, {"_id": "O3", "customerId": "C2"}]
    )
    yield database
    client.drop_database(TEST_DB)


@pytest.mark.skipif(not URI, reason="LOCAL_ATLAS_URI not set")
def test_backfill_sets_only_the_missing_location_and_undo_removes_it(database):
    assert backfill(database) == {db.CUSTOMERS: 2, db.ORDERS: 3}
    assert database[db.ORDERS].find_one({"_id": "O3"}) == {"_id": "O3", "customerId": "C2", "location": "BR"}
    assert backfill(database) == {db.CUSTOMERS: 0, db.ORDERS: 0}
    assert counts(database) == {db.CUSTOMERS: (2, 2), db.ORDERS: (3, 3)}
    assert undo(database) == {db.CUSTOMERS: 2, db.ORDERS: 3}
    assert database[db.CUSTOMERS].find_one({"_id": "C1"}) == {"_id": "C1", "country": "DE"}
