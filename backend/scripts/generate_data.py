"""Generate the synthetic retail dataset as Extended JSON files.

Deterministic: a fixed random seed and a fixed anchor date, so every run
produces the same files. All names are invented; there is no personal data
(no e-mail, phone or address). Run: python -m scripts.generate_data
"""

import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

from bson import json_util

from copilot.config import DATA_DIR

SEED = 20261223
ANCHOR = datetime(2026, 12, 22, 12, 0, tzinfo=timezone.utc)  # "today" in the data
OUT_DIR = DATA_DIR / "seed"
TENANT = "myonlineretail"

# Region mix from the business case: US 40%, EU 40%, LATAM 10%, APAC 10%.
REGIONS = {
    "US": {"weight": 40, "currency": "USD", "countries": ["US"], "carriers": ["ParcelJet", "Coastline Freight"]},
    "EU": {"weight": 40, "currency": "EUR", "countries": ["ES", "DE", "FR", "IT"], "carriers": ["EuroDash", "Rapido Post"]},
    "LATAM": {"weight": 10, "currency": "BRL", "countries": ["BR", "MX"], "carriers": ["Andes Express"]},
    "APAC": {"weight": 10, "currency": "SGD", "countries": ["SG", "AU"], "carriers": ["Lotus Logistics"]},
}
WAREHOUSES = {
    "US": ["WH-US-EAST", "WH-US-WEST"],
    "EU": ["WH-EU-MAD", "WH-EU-FRA"],
    "LATAM": ["WH-LATAM-SAO"],
    "APAC": ["WH-APAC-SIN"],
}
FIRST = ["Ari", "Bel", "Cato", "Dara", "Eno", "Fia", "Gil", "Hana", "Ivo", "Juno", "Kai", "Lior"]
LAST = ["Brightwater", "Copperfield", "Dunmore", "Elmsworth", "Fairhollow", "Greystone", "Hartwell", "Ivybridge"]

CATEGORIES = {
    "outerwear": {"nouns": ["Rain Jacket", "Parka", "Wool Coat", "Puffer Jacket"], "sizes": ["S", "M", "L", "XL"], "price": (89, 249),
                  "attributes": {"material": ["recycled nylon", "wool blend", "cotton canvas"], "waterproof": [True, False]}},
    "footwear": {"nouns": ["Trail Runner", "Leather Boot", "Canvas Sneaker"], "sizes": ["38", "40", "42", "44"], "price": (59, 179),
                 "attributes": {"material": ["leather", "mesh", "canvas"], "sole": ["rubber", "EVA foam"]}},
    "tops": {"nouns": ["Merino Sweater", "Linen Shirt", "Cotton Tee"], "sizes": ["S", "M", "L", "XL"], "price": (19, 99),
             "attributes": {"material": ["merino", "linen", "organic cotton"], "fit": ["regular", "relaxed"]}},
    "bottoms": {"nouns": ["Chino Trousers", "Denim Jeans", "Cargo Shorts"], "sizes": ["28", "30", "32", "34"], "price": (39, 119),
                "attributes": {"material": ["denim", "twill", "ripstop"], "fit": ["slim", "straight"]}},
    "accessories": {"nouns": ["Wool Beanie", "Leather Belt", "Canvas Tote"], "sizes": ["ONE"], "price": (15, 69),
                    "attributes": {"material": ["wool", "leather", "canvas"]}},
}
ADJECTIVES = ["Alder", "Birch", "Cedar", "Drift", "Ember", "Fjord", "Glen", "Harbor", "Isle", "Juniper"]
COLORS = {"BLK": "black", "NVY": "navy", "OLV": "olive", "SND": "sand", "RED": "red"}


def pick_region(rng: random.Random) -> str:
    names = list(REGIONS)
    return rng.choices(names, weights=[REGIONS[n]["weight"] for n in names])[0]


def make_customers(rng: random.Random, count: int = 60) -> list[dict]:
    customers = []
    for i in range(1, count + 1):
        region = pick_region(rng)
        customers.append({
            "_id": f"CUS-{i:04d}",
            "tenantId": TENANT,
            "displayName": f"{rng.choice(FIRST)} {rng.choice(LAST)}",
            "region": region,
            "country": rng.choice(REGIONS[region]["countries"]),
            "tier": rng.choices(["standard", "plus"], weights=[80, 20])[0],
            "locale": "en",
            "createdAt": ANCHOR - timedelta(days=rng.randint(100, 900)),
        })
    # Demo fixture: the customer used on stage lives in Madrid (EU).
    customers[0].update({"displayName": "Ari Brightwater", "region": "EU", "country": "ES", "tier": "standard"})
    return customers


def make_products(rng: random.Random, count: int = 50) -> list[dict]:
    products = []
    categories = list(CATEGORIES)
    for i in range(1, count + 1):
        category = categories[(i - 1) % len(categories)]
        spec = CATEGORIES[category]
        name = f"{rng.choice(ADJECTIVES)} {rng.choice(spec['nouns'])}"
        price = round(rng.uniform(*spec["price"]), 2)
        colors = rng.sample(list(COLORS), k=2)
        variants = [
            {"sku": f"PRD-{i:04d}-{c}-{s}", "color": COLORS[c], "size": s, "price": price}
            for c in colors for s in spec["sizes"]
        ]
        products.append({
            "_id": f"PRD-{i:04d}",
            "tenantId": TENANT,
            "name": name,
            "category": category,
            "description": f"{name} from the MyOnlineRetail {category} line.",
            "attributes": {k: rng.choice(v) for k, v in spec["attributes"].items()},
            "variants": variants,
            "regionAvailability": sorted(rng.sample(list(REGIONS), k=rng.randint(2, 4))),
        })
    # Demo fixture: product 1 is a coat sold in the EU.
    products[0].update({"name": "Alder Wool Coat", "description": "Alder Wool Coat from the MyOnlineRetail outerwear line."})
    if "EU" not in products[0]["regionAvailability"]:
        products[0]["regionAvailability"] = sorted(products[0]["regionAvailability"] + ["EU"])
    return products


def make_inventory(rng: random.Random, products: list[dict]) -> list[dict]:
    rows = []
    for product in products:
        for region in product["regionAvailability"]:
            for warehouse in WAREHOUSES[region]:
                for variant in product["variants"]:
                    rows.append({
                        "_id": f"{variant['sku']}@{warehouse}",
                        "sku": variant["sku"],
                        "productId": product["_id"],
                        "warehouse": warehouse,
                        "region": region,
                        "onHand": rng.randint(0, 40),
                        "reserved": rng.randint(0, 3),
                        "updatedAt": ANCHOR - timedelta(hours=rng.randint(1, 72)),
                    })
    return rows


def status_for_age(rng: random.Random, age_days: int) -> str:
    if rng.random() < 0.04:
        return "cancelled"
    if age_days < 2:
        return "processing"
    if age_days < 7:
        return "shipped"
    if age_days > 10 and rng.random() < 0.06:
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
    offsets = [0, 0.5, 1.5, 5, 12]
    return [{"status": s, "at": placed + timedelta(days=offsets[n])} for n, s in enumerate(steps)]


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
            qty = rng.randint(1, 2)
            # Snapshot of name and price at purchase time: does not change if the catalog changes.
            items.append({"productId": product["_id"], "sku": variant["sku"], "name": product["name"],
                          "color": variant["color"], "size": variant["size"], "unitPrice": variant["price"], "qty": qty})
        orders.append(build_order(rng, i, customer, items, placed, status_for_age(rng, (ANCHOR - placed).days)))
    apply_fixtures(orders, customers, products)
    for order in orders:
        shipment = build_shipment(rng, order)
        if shipment:
            shipments.append(shipment)
    return orders, shipments


def build_order(rng, number, customer, items, placed, status) -> dict:
    subtotal = round(sum(it["unitPrice"] * it["qty"] for it in items), 2)
    shipping = 0.0 if subtotal >= 100 else 6.95
    tax = round(subtotal * 0.1, 2)
    return {
        "_id": f"ORD-{100000 + number}",
        "tenantId": TENANT,
        "customerId": customer["_id"],
        "region": customer["region"],
        "status": status,
        "placedAt": placed,
        "items": items,
        "totals": {"subtotal": subtotal, "shipping": shipping, "tax": tax,
                   "total": round(subtotal + shipping + tax, 2), "currency": REGIONS[customer["region"]]["currency"]},
        "statusHistory": history_for(status, placed),
    }


def apply_fixtures(orders, customers, products) -> None:
    """Fixed orders used by the demo script, so stage answers never change."""
    ari = customers[0]
    coat = products[0]
    variant = next(v for v in coat["variants"] if v["size"] == "M")
    coat_item = {"productId": coat["_id"], "sku": variant["sku"], "name": coat["name"], "color": variant["color"],
                 "size": "M", "unitPrice": variant["price"], "qty": 1}
    # ORD-100001: coat bought 40 days ago and delivered (returns scenario).
    rng = random.Random(1)
    orders[0] = build_order(rng, 1, ari, [coat_item], ANCHOR - timedelta(days=40), "delivered")
    # ORD-100002: order in transit (where is my order scenario).
    other = next(p for p in products[1:] if "EU" in p["regionAvailability"])
    other_variant = other["variants"][0]
    item = {"productId": other["_id"], "sku": other_variant["sku"], "name": other["name"], "color": other_variant["color"],
            "size": other_variant["size"], "unitPrice": other_variant["price"], "qty": 1}
    orders[1] = build_order(rng, 2, ari, [item], ANCHOR - timedelta(days=3), "shipped")


def build_shipment(rng: random.Random, order: dict) -> dict | None:
    if order["status"] in ("processing", "cancelled"):
        return None
    shipped_at = next(h["at"] for h in order["statusHistory"] if h["status"] == "shipped")
    delivered = order["status"] in ("delivered", "return_requested")
    events = [{"status": "picked_up", "at": shipped_at},
              {"status": "in_transit", "at": shipped_at + timedelta(days=1)}]
    if delivered:
        delivered_at = next(h["at"] for h in order["statusHistory"] if h["status"] == "delivered")
        events.append({"status": "delivered", "at": delivered_at})
    number = order["_id"].split("-")[1]
    return {
        "_id": f"SHP-{number}",
        "tenantId": TENANT,
        "orderId": order["_id"],
        "region": order["region"],
        "carrier": rng.choice(REGIONS[order["region"]]["carriers"]),
        "trackingNumber": f"TRK{number}{rng.randint(1000, 9999)}",
        "status": "delivered" if delivered else "in_transit",
        "eta": shipped_at + timedelta(days=4),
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
    inventory = make_inventory(rng, products)
    orders, shipments = make_orders(rng, customers, products)
    for name, docs in [("customers", customers), ("products", products), ("inventory", inventory),
                       ("orders", orders), ("shipments", shipments)]:
        print(f"{name:<10} {len(docs):>5} documents -> {write(name, docs).relative_to(DATA_DIR.parent)}")


if __name__ == "__main__":
    main()
