"""The cart's rules and its API answers (no Atlas). The transaction itself: tests/test_cart_local.py."""

import pytest

from copilot.cart import MAX_LINES, MAX_QTY, CartLine, CartPurchase, best_stock, valid_lines, variant_of
from copilot.checkout import Offer

COAT_M = CartLine("PRD-0001", "navy", "M")


def test_repeated_variants_merge_into_one_line():
    assert valid_lines([COAT_M, COAT_M, CartLine("PRD-0002", "red", "S")]) == [
        CartLine("PRD-0001", "navy", "M", 2),
        CartLine("PRD-0002", "red", "S", 1),
    ]


@pytest.mark.parametrize(
    "lines, message",
    [
        ([], "empty"),
        ([CartLine("PRD-0001", "navy", "M", 0)], "at least 1"),
        ([CartLine("PRD-0001", "navy", "M", MAX_QTY + 1)], f"at most {MAX_QTY}"),
        ([CartLine(f"PRD-{n:04}", "red", "S") for n in range(MAX_LINES + 1)], f"at most {MAX_LINES}"),
    ],
)
def test_the_cart_limits_protect_the_shared_stock(lines, message):
    with pytest.raises(ValueError, match=message):
        valid_lines(lines)


def test_the_warehouse_with_most_units_ships_the_line():
    rows = [
        {"_id": "S@WH-US-EAST", "onHand": 5, "reserved": 4},
        {"_id": "S@WH-US-WEST", "onHand": 9, "reserved": 2},
    ]
    assert best_stock(rows)["_id"] == "S@WH-US-WEST"
    assert best_stock([]) is None


def test_a_variant_is_found_by_color_and_size():
    product = {
        "variants": [{"sku": "A-RED-S", "color": "red", "size": "S"}, {"sku": "A-NVY-M", "color": "navy", "size": "M"}]
    }
    assert variant_of(product, "navy", "M")["sku"] == "A-NVY-M"
    assert variant_of(product, "navy", "XL") is None


def test_an_order_id_is_only_there_when_something_was_written():
    assert CartPurchase(order=None, sold_out=[COAT_M]).order_id is None
    coat = Offer("PRD-0001", "Alder Wool Coat", "PRD-0001-NVY-M", "navy", "M", 1145.90, "BRL", "WH-LATAM-SAO", 1)
    assert CartPurchase(order={"_id": "ORD-500000"}, lines=[coat]).order_id == "ORD-500000"
