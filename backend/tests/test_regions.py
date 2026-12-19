"""The region each customer shops from: Mexico from the US, everyone else from their own."""

from copilot.regions import shopping_region


def test_mexico_shops_from_the_us_warehouses():
    assert shopping_region({"country": "MX", "region": "LATAM"}) == "US"


def test_the_other_countries_keep_their_region():
    customers = [("BR", "LATAM"), ("ES", "EU"), ("US", "US"), ("SG", "APAC")]
    assert [shopping_region({"country": c, "region": r}) for c, r in customers] == [r for _, r in customers]
