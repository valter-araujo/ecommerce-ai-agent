"""One price per currency, the same in every place that shows or charges it.

pricing.golden.json (in the store's front end) holds 3 products x 4 currencies: the shelf price and the cart of
1 and 2 units. The front end's cart is tested against the same file (frontend/src/store/pricing.test.ts).
"""

import json
from datetime import datetime, timezone

import pytest

from copilot.checkout import Shopper, offer_from, order_item, order_of_items, placed_event_document
from copilot.config import REPO_ROOT
from copilot.live import order_event
from copilot.pricing import (
    CURRENCY_RULES,
    REGION_CURRENCY,
    TAX_RATE,
    max_base_price,
    order_totals,
    retail_price,
    shelf_price,
)
from copilot.store import Filters, StoreQuery, card_from, shown_cards
from scripts import generate_data, price_catalog
from scripts.seed import load_seed_documents
from scripts.synthetic_checkout import FunnelFactory, build_catalog

GOLDEN = json.loads((REPO_ROOT / "frontend" / "src" / "store" / "pricing.golden.json").read_text())
CASES = GOLDEN["cases"]
PRODUCTS = {product["_id"]: product for product in load_seed_documents("products")}
CURRENCY_REGION = {currency: region for region, currency in REGION_CURRENCY.items()}
NOW = datetime(2026, 12, 23, 17, 0, tzinfo=timezone.utc)
TOTAL_FIELDS = ("subtotal", "shipping", "tax", "total")


def case_id(case: dict) -> str:
    return f"{case['productId']}-{case['currency']}"


def variant_of(case: dict) -> dict:
    return PRODUCTS[case["productId"]]["variants"][0]


def shopper_in(currency: str) -> Shopper:
    return Shopper("myonlineretail", "s-pricing", "CUS-0001", CURRENCY_REGION[currency], "en")


def stock_row(variant: dict, currency: str) -> dict:
    return {"sku": variant["sku"], "warehouse": f"WH-{CURRENCY_REGION[currency]}", "onHand": 5, "reserved": 0}


def only_totals(totals: dict) -> dict:
    return {field: totals[field] for field in TOTAL_FIELDS}


def test_the_golden_file_has_the_rules_of_pricing_py():
    assert GOLDEN["taxRate"] == TAX_RATE
    assert GOLDEN["shipping"] == {
        code: {"fee": rule.shipping_fee, "freeFrom": rule.free_shipping_from} for code, rule in CURRENCY_RULES.items()
    }
    assert {case["currency"] for case in CASES} == set(CURRENCY_RULES)


@pytest.mark.parametrize("case", CASES, ids=case_id)
def test_the_catalog_base_price_gives_the_golden_shelf_price(case):
    assert variant_of(case)["price"] == case["baseUsd"]
    assert shelf_price(case["baseUsd"], case["currency"]) == case["price"]


@pytest.mark.parametrize("case", CASES, ids=case_id)
def test_window_and_product_page_show_the_shelf_price(case):
    doc = {**PRODUCTS[case["productId"]], "stock": []}
    card = card_from(doc, CURRENCY_REGION[case["currency"]], "en")
    assert (card.price, card.currency) == (case["price"], case["currency"])


@pytest.mark.parametrize("quantity", ["1", "2"])
@pytest.mark.parametrize("case", CASES, ids=case_id)
def test_checkout_order_and_live_feed_charge_the_golden_cart(case, quantity):
    currency = case["currency"]
    offer = offer_from(PRODUCTS[case["productId"]], stock_row(variant_of(case), currency), currency)
    assert offer.price == case["price"]
    order = order_of_items("ORD-512345", shopper_in(currency), [order_item(offer, int(quantity))], currency, NOW)
    assert only_totals(order["totals"]) == case["cart"][quantity]
    assert placed_event_document(shopper_in(currency), offer, order)["value"] == case["cart"][quantity]["total"]
    live = order_event({"operationType": "insert", "fullDocument": order})
    assert (live["total"], live["currency"]) == (case["cart"][quantity]["total"], currency)


@pytest.mark.parametrize("case", CASES, ids=case_id)
def test_synthetic_orders_and_funnel_use_the_shelf_price(case):
    product, variant, currency = PRODUCTS[case["productId"]], variant_of(case), case["currency"]
    assert generate_data.order_item(product, variant, 1, currency)["unitPrice"] == case["price"]
    funnel = FunnelFactory(build_catalog([], list(PRODUCTS.values()), []), rng=None)
    assert funnel.offer(product, variant["sku"], CURRENCY_REGION[currency], currency).price == case["price"]


def test_every_seeded_order_charges_the_shelf_price_of_its_currency():
    for order in load_seed_documents("orders"):
        currency = order["totals"]["currency"]
        for item in order["items"]:
            variant = next(v for v in PRODUCTS[item["productId"]]["variants"] if v["sku"] == item["sku"])
            assert item["unitPrice"] == shelf_price(variant["price"], currency), order["_id"]
            assert 0 < item["unitCost"] < item["unitPrice"], order["_id"]
        totals, rule = order["totals"], CURRENCY_RULES[currency]
        paid = round(totals["subtotal"] - totals["discount"], 2)
        assert totals["subtotal"] == order_totals(order["items"], currency)["subtotal"], order["_id"]
        assert totals["shipping"] == (0.0 if paid >= rule.free_shipping_from else rule.shipping_fee), order["_id"]
        assert totals["tax"] == round(paid * TAX_RATE, 2), order["_id"]
        assert totals["total"] == round(paid + totals["shipping"] + totals["tax"], 2), order["_id"]


def test_every_shelf_price_ends_in_the_currency_retail_cents():
    for product in PRODUCTS.values():
        for variant in product["variants"]:
            for currency, rule in CURRENCY_RULES.items():
                cents = round(shelf_price(variant["price"], currency) % 1, 2)
                assert cents == rule.retail_ending, (variant["sku"], currency)


@pytest.mark.parametrize(
    ("amount", "currency", "expected"),
    [(196.29, "EUR", 195.99), (196.6, "EUR", 196.99), (1145.89, "BRL", 1145.9), (0.2, "USD", 0.99)],
)
def test_retail_price_moves_to_the_nearest_retail_ending(amount, currency, expected):
    assert retail_price(amount, currency) == expected


def test_the_price_ceiling_is_in_the_shopper_currency():
    coat = PRODUCTS["PRD-0001"]
    query = StoreQuery("myonlineretail", "LATAM", "", filters=Filters(max_price=1145.90))
    assert max_base_price(1145.90, "BRL") >= coat["variants"][0]["price"]
    assert [card.id for card in shown_cards([{**coat, "stock": []}], query)] == ["PRD-0001"]
    cheaper = StoreQuery("myonlineretail", "LATAM", "", filters=Filters(max_price=1145.89))
    assert shown_cards([{**coat, "stock": []}], cheaper) == []


def test_the_price_catalog_of_the_screen_covers_every_product_and_currency():
    """pricing.catalog.json (make price-catalog) is what copilot/pricing.py gives today, for all 50 products."""
    on_disk = json.loads(price_catalog.OUT.read_text())
    assert on_disk == price_catalog.catalog()
    assert {row["productId"] for row in on_disk["rows"]} == set(PRODUCTS)
    assert {row["currency"] for row in on_disk["rows"]} == set(CURRENCY_RULES)
