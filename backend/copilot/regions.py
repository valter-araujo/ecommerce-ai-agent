"""The region a customer shops from: it sets the prices, the stock, the offer and the policies they see.

Usually the region on the customer's record. Mexico is a LATAM customer with no warehouse of its own: the US
store sells and ships there, in US dollars, so a Mexican customer never sees the stock in São Paulo.
"""

SHIPS_FROM = {"MX": "US"}  # country -> region whose warehouses serve it, when not its own


def shopping_region(customer: dict) -> str:
    return SHIPS_FROM.get(customer.get("country"), customer["region"])
