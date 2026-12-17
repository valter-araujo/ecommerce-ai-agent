"""Fabricated shopper funnel in checkout_events, so Atlas Charts has conversion and abandonment.

Built from the seeded orders: every seeded order gets the steps that led to it (seen, tapped,
placed), and sessions that only looked or gave up are added around them, so about 4% of the
sessions buy (the business case: conversion from 4% to 8%). Every document is marked
source="synthetic" and has a fixed _id, so make seed can run again without duplicates.
Times are plausible ranges, not measurements.
"""

import random
from dataclasses import dataclass
from datetime import datetime, timedelta

from copilot.checkout import SYNTHETIC, EventType, Offer, Shopper, event_document, placed_event_document
from copilot.pricing import REGION_CURRENCY

RANDOM_SEED = 17
CONVERSION = 0.04  # sessions with an order / sessions that saw a product
TAPPED_WITHOUT_ORDER = 0.06  # share of the other sessions that tapped Buy and left
SOLD_OUT_SHARE = 0.3  # of those, how many hit "sold out" instead of giving up at payment
MINUTES_SEEN_BEFORE_ORDER = (2, 30)
MINUTES_TAPPED_BEFORE_ORDER = (0.2, 2)
BUSY_HOURS_UTC = range(12, 23)  # 9:00 to 19:59 in Brasília


@dataclass(frozen=True)
class Catalog:
    products: dict  # productId -> product
    warehouse_of: dict  # (sku, region) -> first warehouse that stocks it
    customers: list


def build_catalog(customers: list[dict], products: list[dict], inventory: list[dict]) -> Catalog:
    warehouse_of = {}
    for row in sorted(inventory, key=lambda r: r["_id"]):
        warehouse_of.setdefault((row["sku"], row["region"]), row["warehouse"])
    return Catalog({p["_id"]: p for p in products}, warehouse_of, customers)


class FunnelFactory:
    def __init__(self, catalog: Catalog, rng: random.Random):
        self.catalog = catalog
        self.rng = rng
        self.count = 0

    def numbered(self, event: dict) -> dict:
        self.count += 1
        return {"_id": f"SYN-CHK-{self.count:06d}", **event}

    def minutes(self, span: tuple[float, float]) -> timedelta:
        return timedelta(minutes=self.rng.uniform(*span))

    def offer(self, product: dict, sku: str, region: str, currency: str) -> Offer:
        variant = next(v for v in product["variants"] if v["sku"] == sku)
        warehouse = self.catalog.warehouse_of.get((sku, region), "")
        return Offer(
            product["_id"],
            product["name"],
            sku,
            variant["color"],
            variant["size"],
            variant["price"],
            currency,
            warehouse,
            available=0,
        )

    def shopper(self, session: str, customer: dict) -> Shopper:
        return Shopper(customer["tenantId"], session, customer["_id"], customer["region"], customer.get("locale", "en"))

    def bought(self, order: dict, customer: dict) -> list[dict]:
        """The steps behind one seeded order."""
        item = order["items"][0]
        offer = self.offer(
            self.catalog.products[item["productId"]], item["sku"], order["region"], order["totals"]["currency"]
        )
        shopper = self.shopper(f"syn-{order['_id']}", customer)
        placed = order["placedAt"]
        tapped = placed - self.minutes(MINUTES_TAPPED_BEFORE_ORDER)
        seen = tapped - self.minutes(MINUTES_SEEN_BEFORE_ORDER)
        return [
            self.numbered(event_document(EventType.VIEWED, shopper, offer, seen, SYNTHETIC)),
            self.numbered(event_document(EventType.TAPPED, shopper, offer, tapped, SYNTHETIC)),
            self.numbered(placed_event_document(shopper, offer, order, SYNTHETIC)),
        ]

    def browsed(self, number: int, start: datetime, end: datetime) -> list[dict]:
        """A session that saw a product and did not buy: most leave, a few tap Buy and give up."""
        customer = self.rng.choice(self.catalog.customers)
        product = self.rng.choice(list(self.catalog.products.values()))
        sku = self.rng.choice(product["variants"])["sku"]
        offer = self.offer(product, sku, customer["region"], REGION_CURRENCY[customer["region"]])
        shopper = self.shopper(f"syn-browse-{number:05d}", customer)
        seen = self.busy_time(start, end)
        events = [self.numbered(event_document(EventType.VIEWED, shopper, offer, seen, SYNTHETIC))]
        if self.rng.random() < TAPPED_WITHOUT_ORDER:
            tapped = seen + self.minutes(MINUTES_SEEN_BEFORE_ORDER)
            events.append(self.numbered(event_document(EventType.TAPPED, shopper, offer, tapped, SYNTHETIC)))
            if self.rng.random() < SOLD_OUT_SHARE:
                events.append(self.numbered(event_document(EventType.SOLD_OUT, shopper, offer, tapped, SYNTHETIC)))
        return events

    def busy_time(self, start: datetime, end: datetime) -> datetime:
        day = start + timedelta(days=self.rng.randrange(max((end - start).days, 1)))
        hour = self.rng.choice(BUSY_HOURS_UTC)
        return day.replace(hour=hour, minute=self.rng.randrange(60), second=0, microsecond=0)


def synthetic_checkout_events(customers, products, inventory, orders) -> list[dict]:
    """Deterministic: the same seed data gives the same documents."""
    factory = FunnelFactory(build_catalog(customers, products, inventory), random.Random(RANDOM_SEED))
    by_id = {c["_id"]: c for c in customers}
    events = [event for order in orders for event in factory.bought(order, by_id[order["customerId"]])]
    start = min(order["placedAt"] for order in orders)
    end = max(order["placedAt"] for order in orders)
    browsing_sessions = round(len(orders) / CONVERSION) - len(orders)
    for number in range(browsing_sessions):
        events.extend(factory.browsed(number, start, end))
    return events
