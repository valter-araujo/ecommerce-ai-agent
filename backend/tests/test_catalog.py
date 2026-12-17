"""The store catalog: unique names, coherent materials, three languages and ratings (scripts/catalog.py)."""

import json

from copilot.config import DATA_DIR
from scripts.catalog import NOUNS, add_ratings, polish_catalog

PRODUCTS = json.loads((DATA_DIR / "seed" / "products.json").read_text())
ADJECTIVES = ["Alder", "Birch", "Cedar"]


def test_every_product_has_a_unique_name_and_the_material_of_its_noun():
    names = [product["name"] for product in PRODUCTS]
    assert len(set(names)) == len(names)
    for product in PRODUCTS:
        noun = product["name"].split(" ", 1)[1]
        assert product["attributes"]["material"] == NOUNS[noun].material
        assert product["image"] == NOUNS[noun].image


def test_every_product_reads_in_portuguese_and_spanish():
    for product in PRODUCTS:
        assert set(product["locales"]) == {"pt", "es"}
        assert all(text["name"] and text["description"] for text in product["locales"].values())


def test_the_stage_coat_keeps_its_name():
    assert PRODUCTS[0]["name"] == "Alder Wool Coat"


def test_a_taken_name_moves_to_the_next_free_adjective():
    products = [{"name": "Cedar Parka"}, {"name": "Cedar Parka"}, {"name": "Cedar Parka"}]
    polish_catalog(products, ADJECTIVES)
    assert [p["name"] for p in products] == ["Cedar Parka", "Alder Parka", "Birch Parka"]


def test_ratings_average_the_reviews_and_say_how_many():
    products = [{"_id": "P1"}, {"_id": "P2"}]
    add_ratings(products, [{"productId": "P1", "rating": 4}, {"productId": "P1", "rating": 5}])
    assert products[0]["rating"] == {"average": 4.5, "count": 2}
    assert products[1]["rating"] == {"average": None, "count": 0}
