"""«Favoritos»: the document and what the screen sees (no Atlas)."""

from datetime import datetime, timezone

from copilot import db
from copilot.checkout import Shopper
from copilot.favorites import favorite_document, favorite_id, favorite_view

NOW = datetime(2026, 12, 23, 17, 0, tzinfo=timezone.utc)
CARLA = Shopper("myonlineretail", "s1", "CUS-0001", "EU", "pt-BR")
COAT = {
    "_id": "PRD-0007",
    "locales": {"pt": {"name": "Casaco de Lã Alder"}, "es": {"name": "Abrigo de Lana Alder"}},
    "name": "Alder Wool Coat",
    "image": "coat",
    "variants": [{"color": "camel"}, {"color": "black"}],
}


def test_one_favorite_per_shopper_and_product_in_any_region():
    abroad = Shopper("myonlineretail", "s2", "CUS-0001", "LATAM", "es")
    assert favorite_id(CARLA, "PRD-0007") == favorite_id(abroad, "PRD-0007") == "myonlineretail:CUS-0001:PRD-0007"


def test_the_document_keeps_name_and_drawing_and_is_live_demo():
    document = favorite_document(CARLA, COAT, NOW)
    assert document["name"] == "Alder Wool Coat" and document["image"] == "coat" and document["color"] == "camel"
    assert document["source"] == db.LIVE_DEMO and document["savedAt"] == NOW


def test_the_screen_gets_no_tenant_or_customer():
    view = favorite_view(favorite_document(CARLA, COAT, NOW))
    assert view == {
        "product_id": "PRD-0007",
        "name": "Alder Wool Coat",
        "image": "coat",
        "color": "camel",
        "saved_at": "2026-12-23T17:00:00+00:00",
    }


def test_a_product_without_variants_has_no_color():
    assert favorite_document(CARLA, {"_id": "PRD-0001", "name": "Tee"}, NOW)["color"] is None


def test_the_list_speaks_the_screen_language():
    document = favorite_document(CARLA, COAT, NOW)
    assert favorite_view(document, "pt-BR")["name"] == "Casaco de Lã Alder"
    assert favorite_view(document, "es")["name"] == "Abrigo de Lana Alder"
    assert favorite_view({**document, "names": {}}, "pt-BR")["name"] == "Alder Wool Coat"
