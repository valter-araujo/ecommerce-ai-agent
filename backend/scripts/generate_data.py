"""Generate the synthetic retail dataset as Extended JSON files.

Deterministic: a fixed random seed and a fixed anchor date, so every run
produces the same files. All names are invented; there is no personal data
(no e-mail, phone or address). Run: python -m scripts.generate_data
"""

import random
from datetime import datetime, timedelta
from pathlib import Path

from bson import json_util

from copilot.config import DATA_DIR, DEFAULT_TENANT_ID
from copilot.pricing import BASE_CURRENCY, REGION_CURRENCY, order_totals, retail_price, variant_cost, variant_price
from copilot.seed_data import SEED_ANCHOR
from scripts.catalog import add_ratings, polish_catalog
from scripts.customer_names import name_customers
from scripts.order_history import (
    PROMISED_TRANSIT_DAYS,
    apply_coupons,
    assign_buyers,
    describe_returns,
    is_stage_order,
    retime_orders,
)
from scripts.synthetic_marketing import FxTable, add_usd_values, make_fx_rates, make_marketing_spend
from scripts.synthetic_reviews import make_reviews

SEED = 20261223
ANCHOR = SEED_ANCHOR  # "today" in the data; make seed moves it to the day of the load
OUT_DIR = DATA_DIR / "seed"
TENANT = DEFAULT_TENANT_ID
# CUS-0020: the first Brazilian customer the generator creates; ORD-100006 and ORD-100064 are hers.
BRAZIL_CUSTOMER_INDEX = 19
BRAZIL_ORDERS = [(6, 3, "shipped"), (64, 10, "delivered")]  # (order number, age in days, status)

# Region mix from the business case: US 40%, EU 40%, LATAM 10%, APAC 10%.
REGIONS = {
    "US": {
        "weight": 40,
        "currency": REGION_CURRENCY["US"],
        "countries": ["US"],
        "carriers": ["ParcelJet", "Coastline Freight"],
    },
    "EU": {
        "weight": 40,
        "currency": REGION_CURRENCY["EU"],
        "countries": ["ES", "DE", "FR", "IT"],
        "carriers": ["EuroDash", "Rapido Post"],
    },
    "LATAM": {
        "weight": 10,
        "currency": REGION_CURRENCY["LATAM"],
        "countries": ["BR", "MX"],
        "carriers": ["Andes Express"],
    },
    "APAC": {
        "weight": 10,
        "currency": REGION_CURRENCY["APAC"],
        "countries": ["SG", "AU"],
        "carriers": ["Lotus Logistics"],
    },
}
WAREHOUSES = {
    "US": ["WH-US-EAST", "WH-US-WEST"],
    "EU": ["WH-EU-MAD", "WH-EU-FRA"],
    "LATAM": ["WH-LATAM-SAO"],
    "APAC": ["WH-APAC-SIN"],
}
# Placeholder names drawn with the base data (kept so no other drawn value moves);
# scripts/customer_names.py then gives every customer a name from their country.
FIRST = ["Ari", "Bel", "Cato", "Dara", "Eno", "Fia", "Gil", "Hana", "Ivo", "Juno", "Kai", "Lior"]
LAST = ["Brightwater", "Copperfield", "Dunmore", "Elmsworth", "Fairhollow", "Greystone", "Hartwell", "Ivybridge"]

CATEGORIES = {
    "outerwear": {
        "nouns": ["Rain Jacket", "Parka", "Wool Coat", "Puffer Jacket"],
        "sizes": ["S", "M", "L", "XL"],
        "price": (89, 249),
        "attributes": {"material": ["recycled nylon", "wool blend", "cotton canvas"], "waterproof": [True, False]},
    },
    "footwear": {
        "nouns": ["Trail Runner", "Leather Boot", "Canvas Sneaker"],
        "sizes": ["38", "40", "42", "44"],
        "price": (59, 179),
        "attributes": {"material": ["leather", "mesh", "canvas"], "sole": ["rubber", "EVA foam"]},
    },
    "tops": {
        "nouns": ["Merino Sweater", "Linen Shirt", "Cotton Tee"],
        "sizes": ["S", "M", "L", "XL"],
        "price": (19, 99),
        "attributes": {"material": ["merino", "linen", "organic cotton"], "fit": ["regular", "relaxed"]},
    },
    "bottoms": {
        "nouns": ["Chino Trousers", "Denim Jeans", "Cargo Shorts"],
        "sizes": ["28", "30", "32", "34"],
        "price": (39, 119),
        "attributes": {"material": ["denim", "twill", "ripstop"], "fit": ["slim", "straight"]},
    },
    "accessories": {
        "nouns": ["Wool Beanie", "Leather Belt", "Canvas Tote"],
        "sizes": ["ONE"],
        "price": (15, 69),
        "attributes": {"material": ["wool", "leather", "canvas"]},
    },
}
ADJECTIVES = ["Alder", "Birch", "Cedar", "Drift", "Ember", "Fjord", "Glen", "Harbor", "Isle", "Juniper"]
COLORS = {"BLK": "black", "NVY": "navy", "OLV": "olive", "SND": "sand", "RED": "red"}
# What the store pays the supplier, as a share of the selling price (plausible apparel ranges, not measured).
COST_SHARE = {
    "outerwear": (0.42, 0.52),
    "footwear": (0.45, 0.55),
    "tops": (0.30, 0.42),
    "bottoms": (0.35, 0.45),
    "accessories": (0.25, 0.38),
}
FIRST_CUSTOMERS = 60  # the customers the demo script knows (stage fixtures live among them)
MORE_CUSTOMERS = 200
# Every enrichment draws from its own generator, so adding one never moves the values drawn before it.
COST_SEED = SEED + 1
CUSTOMERS_SEED = SEED + 2
BUYERS_SEED = SEED + 3
TIMING_SEED = SEED + 4
SHIPPING_SEED = SEED + 5
NAMES_SEED = SEED + 6
COUPONS_SEED = SEED + 7
RETURNS_SEED = SEED + 8
REVIEWS_SEED = SEED + 9
MARKETING_SEED = SEED + 10
FX_SEED = SEED + 11

CANCEL_CHANCE = 0.04
RETURN_CHANCE = 0.06  # for orders delivered more than RETURN_AFTER_DAYS ago
RETURN_AFTER_DAYS = 10
# Days after placement of each status step of the base orders: placed, processing, shipped, delivered,
# return_requested. Only the stage orders keep them; scripts/order_history.py varies the others.
STEP_OFFSETS_DAYS = [0, 0.5, 1.5, 5, 12]
STAGE_PROMISED_DAYS = 4  # eta of the stage shipments: shipped + 4 days


def pick_region(rng: random.Random) -> str:
    names = list(REGIONS)
    return rng.choices(names, weights=[REGIONS[n]["weight"] for n in names])[0]


def new_customer(rng: random.Random, number: int) -> dict:
    region = pick_region(rng)
    return {
        "_id": f"CUS-{number:04d}",
        "tenantId": TENANT,
        "displayName": f"{rng.choice(FIRST)} {rng.choice(LAST)}",
        "region": region,
        "country": rng.choice(REGIONS[region]["countries"]),
        "tier": rng.choices(["standard", "plus"], weights=[80, 20])[0],
        "locale": "en",
        "createdAt": ANCHOR - timedelta(days=rng.randint(100, 900)),
    }


def make_customers(rng: random.Random, count: int = FIRST_CUSTOMERS) -> list[dict]:
    customers = [new_customer(rng, number) for number in range(1, count + 1)]
    # Demo fixture: the customer used on stage lives in Madrid (EU).
    customers[0].update({"region": "EU", "country": "ES", "tier": "standard"})
    # Demo fixture: the first Brazilian customer (Ana Souza) speaks Portuguese.
    customers[BRAZIL_CUSTOMER_INDEX].update({"locale": "pt-BR"})
    return customers


def add_locations(customers: list[dict], orders: list[dict]) -> None:
    """location = the customer's ISO country, on the customer and on each of their orders.

    The first field of the proposed shard key {location, customerId} (README, sharding); the cluster is
    not sharded. It is the country of the customer, not of the purchase. Run after assign_buyers.
    """
    country = {customer["_id"]: customer["country"] for customer in customers}
    for customer in customers:
        customer["location"] = customer["country"]
    for order in orders:
        order["location"] = country[order["customerId"]]


def make_more_customers(rng: random.Random, first_number: int, count: int = MORE_CUSTOMERS) -> list[dict]:
    """Shoppers who bought once or never: without them almost every customer is a repeat buyer."""
    return [new_customer(rng, number) for number in range(first_number, first_number + count)]


def make_products(rng: random.Random, count: int = 50) -> list[dict]:
    products = []
    categories = list(CATEGORIES)
    for i in range(1, count + 1):
        category = categories[(i - 1) % len(categories)]
        spec = CATEGORIES[category]
        name = f"{rng.choice(ADJECTIVES)} {rng.choice(spec['nouns'])}"
        price = retail_price(round(rng.uniform(*spec["price"]), 2), BASE_CURRENCY)  # base price, US dollars
        colors = rng.sample(list(COLORS), k=2)
        variants = [
            {"sku": f"PRD-{i:04d}-{c}-{s}", "color": COLORS[c], "size": s, "price": price}
            for c in colors
            for s in spec["sizes"]
        ]
        products.append(
            {
                "_id": f"PRD-{i:04d}",
                "tenantId": TENANT,
                "name": name,
                "category": category,
                "description": f"{name} from the MyOnlineRetail {category} line.",
                "attributes": {k: rng.choice(v) for k, v in spec["attributes"].items()},
                "variants": variants,
                "regionAvailability": sorted(rng.sample(list(REGIONS), k=rng.randint(2, 4))),
            }
        )
    # Demo fixture: product 1 is a coat sold in the EU.
    products[0].update(
        {"name": "Alder Wool Coat", "description": "Alder Wool Coat from the MyOnlineRetail outerwear line."}
    )
    if "EU" not in products[0]["regionAvailability"]:
        products[0]["regionAvailability"] = sorted(products[0]["regionAvailability"] + ["EU"])
    return products


def add_unit_costs(rng: random.Random, products: list[dict]) -> None:
    """variants[].unitCost: one cost share per product, applied to the price of each of its variants."""
    for product in products:
        share = rng.uniform(*COST_SHARE[product["category"]])
        for variant in product["variants"]:
            variant["unitCost"] = round(variant["price"] * share, 2)


# Demo-day stock: the audience buys freely without emptying the store, except three products kept
# at 2 units per region (first warehouse only), so two purchases show the low-stock alert, then "sold out",
# and two already sold out everywhere, to show the store's sold-out flow (badge, similar products).
DEMO_STOCK_FLOOR = 60  # every other variant: 60 to 140 units in each warehouse
# Alder Wool Coat (the offer), Fjord Leather Boot, Fjord Wool Beanie
LOW_STOCK_PRODUCTS = ("PRD-0001", "PRD-0007", "PRD-0010")
LOW_STOCK_UNITS = 2
SOLD_OUT_PRODUCTS = ("PRD-0004", "PRD-0012")  # Juniper Denim Jeans, Glen Trail Runner


def stock_for_demo(inventory: list[dict]) -> None:
    """Scales the generated stock up for the demo; no random draw, so the orders that follow stay the same."""
    for row in inventory:
        if row["productId"] in SOLD_OUT_PRODUCTS:
            row["onHand"], row["reserved"] = 0, 0
            continue
        if row["productId"] in LOW_STOCK_PRODUCTS:  # 2 in the region's first warehouse only, so the page says "2 left"
            available = LOW_STOCK_UNITS if row["warehouse"] == WAREHOUSES[row["region"]][0] else 0
        else:
            available = DEMO_STOCK_FLOOR + 2 * row["onHand"]
        row["onHand"] = row["reserved"] + available


def make_inventory(rng: random.Random, products: list[dict]) -> list[dict]:
    rows = []
    for product in products:
        for region in product["regionAvailability"]:
            for warehouse in WAREHOUSES[region]:
                for variant in product["variants"]:
                    on_hand = rng.randint(0, 40)
                    reserved = min(rng.randint(0, 3), on_hand)  # a warehouse cannot hold more than it has
                    rows.append(
                        {
                            "_id": f"{variant['sku']}@{warehouse}",
                            "sku": variant["sku"],
                            "productId": product["_id"],
                            "warehouse": warehouse,
                            "region": region,
                            "onHand": on_hand,
                            "reserved": reserved,
                            "updatedAt": ANCHOR - timedelta(hours=rng.randint(1, 72)),
                        }
                    )
    return rows


def status_for_age(rng: random.Random, age_days: int) -> str:
    if rng.random() < CANCEL_CHANCE:
        return "cancelled"
    if age_days < 2:
        return "processing"
    if age_days < 7:
        return "shipped"
    if age_days > RETURN_AFTER_DAYS and rng.random() < RETURN_CHANCE:
        return "return_requested"
    return "delivered"


def history_for(status: str, placed: datetime) -> list[dict]:
    steps = {
        "processing": ["placed", "processing"],
        "shipped": ["placed", "processing", "shipped"],
        "delivered": ["placed", "processing", "shipped", "delivered"],
        "return_requested": ["placed", "processing", "shipped", "delivered", "return_requested"],
        "cancelled": ["placed", "cancelled"],
    }[status]
    return [
        {"status": step, "at": placed + timedelta(days=STEP_OFFSETS_DAYS[number])} for number, step in enumerate(steps)
    ]


def make_orders(rng, customers, products, count: int = 300) -> tuple[list[dict], list[dict]]:
    orders, shipments = [], []
    for i in range(1, count + 1):
        customer = rng.choice(customers)
        region = customer["region"]
        sellable = [p for p in products if region in p["regionAvailability"]]
        placed = ANCHOR - timedelta(days=rng.randint(0, 89), hours=rng.randint(0, 23))
        items = []
        for product in rng.sample(sellable, k=rng.randint(1, 3)):
            variant = rng.choice(product["variants"])
            items.append(order_item(product, variant, rng.randint(1, 2), REGION_CURRENCY[region]))
        orders.append(build_order(i, customer, items, placed, status_for_age(rng, (ANCHOR - placed).days)))
    apply_fixtures(orders, customers, products)
    for order in orders:
        shipment = build_shipment(rng, order)
        if shipment:
            shipments.append(shipment)
    return orders, shipments


def order_item(product: dict, variant: dict, qty: int, currency: str) -> dict:
    """Snapshot of name, category, price and cost at purchase time, in the order's currency (copilot/pricing.py)."""
    return {
        "productId": product["_id"],
        "sku": variant["sku"],
        "name": product["name"],
        "category": product["category"],
        "color": variant["color"],
        "size": variant["size"],
        "unitPrice": variant_price(variant, currency),
        "unitCost": variant_cost(variant, currency),
        "qty": qty,
    }


def build_order(number, customer, items, placed, status) -> dict:
    return {
        "_id": f"ORD-{100000 + number}",
        "tenantId": TENANT,
        "customerId": customer["_id"],
        "region": customer["region"],
        "status": status,
        "placedAt": placed,
        "items": items,
        "totals": order_totals(items, REGIONS[customer["region"]]["currency"]),
        "coupon": None,
        "statusHistory": history_for(status, placed),
    }


def apply_fixtures(orders, customers, products) -> None:
    """Fixed orders used by the demo script, so stage answers never change."""
    apply_stage_fixtures(orders, customers, products)
    apply_brazil_fixtures(orders, customers[BRAZIL_CUSTOMER_INDEX])


def apply_brazil_fixtures(orders, ana) -> None:
    """Ana's two orders keep their ids and items; only their dates and status move to demo-friendly ones."""
    for number, age_days, status in BRAZIL_ORDERS:
        index = number - 1
        orders[index] = build_order(number, ana, orders[index]["items"], ANCHOR - timedelta(days=age_days), status)


def apply_stage_fixtures(orders, customers, products) -> None:
    ari = customers[0]
    coat = products[0]
    coat_size_m = next(variant for variant in coat["variants"] if variant["size"] == "M")
    # ORD-100001: coat bought 40 days ago and delivered (returns scenario).
    orders[0] = build_order(
        1,
        ari,
        [order_item(coat, coat_size_m, 1, REGION_CURRENCY[ari["region"]])],
        ANCHOR - timedelta(days=40),
        "delivered",
    )
    # ORD-100002: order in transit (where is my order scenario).
    other = next(product for product in products[1:] if "EU" in product["regionAvailability"])
    orders[1] = build_order(
        2,
        ari,
        [order_item(other, other["variants"][0], 1, REGION_CURRENCY[ari["region"]])],
        ANCHOR - timedelta(days=3),
        "shipped",
    )


def ship_orders(rng: random.Random, orders: list[dict], stage_shipments: list[dict]) -> list[dict]:
    """Stage orders keep the shipment drawn with the base data; the others get one for their new dates."""
    kept = {shipment["orderId"]: shipment for shipment in stage_shipments}
    shipments = []
    for order in orders:
        if is_stage_order(order):
            shipment = kept.get(order["_id"])
        else:
            shipment = build_shipment(rng, order, PROMISED_TRANSIT_DAYS[order["region"]])
        if shipment:
            shipments.append(shipment)
    return shipments


def build_shipment(rng: random.Random, order: dict, promised_days: float = STAGE_PROMISED_DAYS) -> dict | None:
    shipped_at = next((h["at"] for h in order["statusHistory"] if h["status"] == "shipped"), None)
    if shipped_at is None:  # not shipped yet, or cancelled
        return None
    eta = shipped_at + timedelta(days=promised_days)
    delivered_at = next((h["at"] for h in order["statusHistory"] if h["status"] == "delivered"), None)
    events = [{"status": "picked_up", "at": shipped_at}, {"status": "in_transit", "at": shipped_at + timedelta(days=1)}]
    if delivered_at:
        events.append({"status": "delivered", "at": delivered_at})
    number = order["_id"].split("-")[1]
    return {
        "_id": f"SHP-{number}",
        "tenantId": TENANT,
        "orderId": order["_id"],
        "region": order["region"],
        "carrier": rng.choice(REGIONS[order["region"]]["carriers"]),
        "trackingNumber": f"TRK{number}{rng.randint(1000, 9999)}",
        "status": "delivered" if delivered_at else "in_transit",
        "eta": eta,
        "deliveredAt": delivered_at,
        "onTime": delivered_at <= eta if delivered_at else None,  # None: still on the way
        "events": events,
    }


def write(name: str, docs: list[dict]) -> Path:
    path = OUT_DIR / f"{name}.json"
    path.write_text(json_util.dumps(docs, indent=1, json_options=json_util.RELAXED_JSON_OPTIONS) + "\n")
    return path


def main() -> None:
    rng = random.Random(SEED)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    customers = make_customers(rng)
    products = make_products(rng)
    polish_catalog(products, ADJECTIVES)
    add_unit_costs(random.Random(COST_SEED), products)
    inventory = make_inventory(rng, products)
    stock_for_demo(inventory)
    orders, base_shipments = make_orders(rng, customers, products)
    customers += make_more_customers(random.Random(CUSTOMERS_SEED), first_number=len(customers) + 1)
    name_customers(random.Random(NAMES_SEED), customers)
    assign_buyers(random.Random(BUYERS_SEED), orders, customers)
    add_locations(customers, orders)
    retime_orders(random.Random(TIMING_SEED), orders, now=ANCHOR)
    apply_coupons(random.Random(COUPONS_SEED), orders, customers)
    describe_returns(random.Random(RETURNS_SEED), orders)
    shipments = ship_orders(random.Random(SHIPPING_SEED), orders, base_shipments)
    reviews = make_reviews(random.Random(REVIEWS_SEED), orders, now=ANCHOR)
    add_ratings(products, reviews)
    marketing_spend = make_marketing_spend(random.Random(MARKETING_SEED), orders, TENANT)
    fx_rates = make_fx_rates(random.Random(FX_SEED), min(o["placedAt"] for o in orders), ANCHOR)
    add_usd_values(FxTable(fx_rates), orders, marketing_spend)
    for name, docs in [
        ("customers", customers),
        ("products", products),
        ("inventory", inventory),
        ("orders", orders),
        ("shipments", shipments),
        ("reviews", reviews),
        ("marketing_spend", marketing_spend),
        ("fx_rates", fx_rates),
    ]:
        print(f"{name:<16} {len(docs):>5} documents -> {write(name, docs).name}")


if __name__ == "__main__":
    main()
