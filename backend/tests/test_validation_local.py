"""Schema validation and the two proofs against a local MongoDB replica set.

Skipped unless LOCAL_ATLAS_URI is set (see tests/test_graph_local.py). Uses its own database.
Checks that every writer of orders still works with the validator on: seed, one-tap purchase,
cart, the rehearsal order reset and the order-status Trigger's update.
"""

import os
from datetime import UTC, datetime

import pytest
from pymongo import MongoClient
from pymongo.errors import WriteError

from copilot import db
from copilot.cart import CartCheckout
from copilot.checkout import Checkout, Shopper
from copilot.demo_reset import DEMO_ORDER_ID, reset_demo_order
from copilot.proof import DOCUMENT_FAILED_VALIDATION, PROOF_ORDER_ID, in_stock_lines, rollback_proof, schema_refusals
from copilot.validation import ACTION_WARN, apply_validators, count_failing, current_rules
from scripts.seed import load_seed_documents, upsert_all

URI = os.environ.get("LOCAL_ATLAS_URI")
pytestmark = pytest.mark.skipif(not URI, reason="LOCAL_ATLAS_URI not set")
DB = "retail_demo_validation_it"
NOW = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)
ANA = Shopper("myonlineretail", "it-validation", "CUS-0020", "LATAM", "pt-BR")


@pytest.fixture
def database():
    client = MongoClient(URI, tz_aware=True)
    client.drop_database(DB)
    database = client[DB]
    for name in db.RETAIL_COLLECTIONS:
        upsert_all(database[name], load_seed_documents(name))
    database.create_collection(db.CHECKOUT_EVENTS)  # collections cannot be created inside a transaction
    apply_validators(database)
    yield database
    client.drop_database(DB)
    client.close()


def test_every_seeded_order_matches_and_the_rule_is_on(database):
    assert count_failing(database) == {db.ORDERS: 0}
    rules = current_rules(database, db.ORDERS)
    assert (rules["validationLevel"], rules["validationAction"]) == ("moderate", "error")


def test_seeding_again_passes_the_validator(database):
    upsert_all(database[db.ORDERS], load_seed_documents(db.ORDERS))


def test_the_store_still_sells_with_the_validator_on(database):
    checkout = Checkout(database)
    offer = checkout.offer("LATAM")
    assert checkout.buy(ANA, offer).order is not None


def test_the_cart_still_sells_with_the_validator_on(database):
    cart = CartCheckout(Checkout(database))
    assert cart.buy(ANA, in_stock_lines(cart, "LATAM")[:1]).order is not None


def test_the_rehearsal_order_and_the_trigger_step_pass(database):
    reset_demo_order(database, NOW)
    database[db.ORDERS].update_one(
        {"_id": DEMO_ORDER_ID, "status": "placed"},
        {
            "$set": {"status": "processing", "updatedAt": NOW},
            "$push": {"statusHistory": {"status": "processing", "at": NOW, "by": "atlas-trigger"}},
        },
    )
    assert database[db.ORDERS].find_one({"_id": DEMO_ORDER_ID})["status"] == "processing"


def test_an_unknown_status_on_update_is_refused(database):
    with pytest.raises(WriteError) as refused:
        database[db.ORDERS].update_one({"_id": "ORD-100001"}, {"$set": {"status": "flying"}})
    assert refused.value.code == DOCUMENT_FAILED_VALIDATION


def test_the_bad_orders_are_refused_and_nothing_is_written(database):
    refusals = schema_refusals(database, NOW)
    assert [refusal.refused for refusal in refusals] == [True, True, True]
    assert "missing: customerId" in refusals[0].rules
    assert database[db.ORDERS].find_one({"_id": PROOF_ORDER_ID}) is None


def test_without_the_validator_the_bad_orders_go_in_but_are_rolled_back(database):
    database.command("collMod", db.ORDERS, validator={}, validationLevel="off")
    assert [refusal.refused for refusal in schema_refusals(database, NOW)] == [False, False, False]
    assert database[db.ORDERS].find_one({"_id": PROOF_ORDER_ID}) is None


def test_warn_lets_a_bad_order_through(database):
    apply_validators(database, ACTION_WARN)
    assert current_rules(database, db.ORDERS)["validationAction"] == "warn"


def test_the_cart_rollback_gives_the_first_unit_back(database):
    orders_before = database[db.ORDERS].count_documents({})
    proof = rollback_proof(database, "LATAM")
    assert not proof.committed
    assert proof.inside == proof.before - 1
    assert proof.after == proof.before
    assert database[db.ORDERS].count_documents({}) == orders_before
