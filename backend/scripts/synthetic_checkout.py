"""Fabricated shopper funnel in checkout_events, so Atlas Charts has conversion and abandonment.

Built from the seeded orders: every seeded order gets the steps that led to it (seen, added to
cart, checkout started, tapped, placed), and sessions that only looked or gave up are added
around them, so about 4% of the sessions buy (the business case: conversion from 4% to 8%),
about 12% add to cart (two in three carts are abandoned) and each session has a marketing
channel and utmSource, the same channels as marketing_spend. Every document is marked
source="synthetic" and has a fixed _id, so make seed can run again without duplicates.
Times are plausible ranges, not measurements.
"""

import random
from dataclasses import dataclass
from datetime import datetime, timedelta

from copilot.checkout import SYNTHETIC, EventType, Offer, Shopper, event_document, placed_event_document
from copilot.pricing import REGION_CURRENCY, variant_price

RANDOM_SEED = 17
CONVERSION = 0.04  # sessions with an order / sessions that saw a product
CART_RATE = 0.12  # sessions that added to cart / sessions that saw a product
CHECKOUT_RATE = 0.06  # sessions that started checkout / sessions that saw a product
TAPPED_AT_CHECKOUT = 0.5  # of the checkouts without an order, how many tapped Buy before leaving
SOLD_OUT_SHARE = 0.3  # of those, how many hit "sold out" instead of giving up at payment
MINUTES_SEEN_BEFORE_CART = (1, 20)
MINUTES_CART_BEFORE_CHECKOUT = (0.5, 10)
MINUTES_CHECKOUT_BEFORE_TAP = (0.5, 5)
MINUTES_TAPPED_BEFORE_ORDER = (0.2, 2)
# Where sessions come from: (weight among sessions that only browse, weight among buyers) and the
# utmSource values of the channel. Plausible mixes, not measured; email converts best, social worst.
CHANNELS = {
    "direct": ((20, 25), ["(direct)"]),
    "organic_search": ((30, 25), ["google", "bing"]),
    "paid_search": ((20, 22), ["google", "bing"]),
    "paid_social": ((18, 10), ["instagram", "facebook", "tiktok"]),
    "email": ((5, 12), ["newsletter"]),
    "affiliate": ((7, 6), ["stylehub", "dealfinder"]),
}
BUSY_HOURS_UTC = range(12, 23)
# The same rates, among the sessions that do not buy (the buyers already did every step).
ABANDONED_CART_SHARE = (CART_RATE - CONVERSION) / (1 - CONVERSION)
ABANDONED_CHECKOUT_SHARE = (CHECKOUT_RATE - CONVERSION) / (CART_RATE - CONVERSION)  # 9:00 to 19:59 in Brasília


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
            variant_price(variant, currency),
            currency,
            warehouse,
            available=0,
        )

    def shopper(self, session: str, customer: dict, buyer: bool) -> Shopper:
        weights = [mix[1] if buyer else mix[0] for mix, _ in CHANNELS.values()]
        channel = self.rng.choices(list(CHANNELS), weights=weights)[0]
        utm_source = self.rng.choice(CHANNELS[channel][1])
        return Shopper(
            customer["tenantId"],
            session,
            customer["_id"],
            customer["region"],
            customer.get("locale", "en"),
            channel,
            utm_source,
            customer.get("country", ""),
        )

    def step(self, event_type: str, shopper: Shopper, offer: Offer, at: datetime) -> dict:
        return self.numbered(event_document(event_type, shopper, offer, at, SYNTHETIC))

    def bought(self, order: dict, customer: dict) -> list[dict]:
        """The steps behind one seeded order."""
        item = order["items"][0]
        offer = self.offer(
            self.catalog.products[item["productId"]], item["sku"], order["region"], order["totals"]["currency"]
        )
        shopper = self.shopper(f"syn-{order['_id']}", customer, buyer=True)
        placed = order["placedAt"]
        tapped = placed - self.minutes(MINUTES_TAPPED_BEFORE_ORDER)
        checkout = tapped - self.minutes(MINUTES_CHECKOUT_BEFORE_TAP)
        carted = checkout - self.minutes(MINUTES_CART_BEFORE_CHECKOUT)
        seen = carted - self.minutes(MINUTES_SEEN_BEFORE_CART)
        return [
            self.step(EventType.VIEWED, shopper, offer, seen),
            self.step(EventType.ADDED_TO_CART, shopper, offer, carted),
            self.step(EventType.CHECKOUT_STARTED, shopper, offer, checkout),
            self.step(EventType.TAPPED, shopper, offer, tapped),
            self.numbered(placed_event_document(shopper, offer, order, SYNTHETIC)),
        ]

    def browsed(self, number: int, start: datetime, end: datetime) -> list[dict]:
        """A session that saw a product and did not buy: most leave, some abandon the cart or the checkout."""
        customer = self.rng.choice(self.catalog.customers)
        product = self.rng.choice(list(self.catalog.products.values()))
        sku = self.rng.choice(product["variants"])["sku"]
        offer = self.offer(product, sku, customer["region"], REGION_CURRENCY[customer["region"]])
        shopper = self.shopper(f"syn-browse-{number:05d}", customer, buyer=False)
        at = self.busy_time(start, end)
        events = [self.step(EventType.VIEWED, shopper, offer, at)]
        if self.rng.random() >= ABANDONED_CART_SHARE:
            return events
        at += self.minutes(MINUTES_SEEN_BEFORE_CART)
        events.append(self.step(EventType.ADDED_TO_CART, shopper, offer, at))
        if self.rng.random() >= ABANDONED_CHECKOUT_SHARE:
            return events
        at += self.minutes(MINUTES_CART_BEFORE_CHECKOUT)
        events.append(self.step(EventType.CHECKOUT_STARTED, shopper, offer, at))
        if self.rng.random() >= TAPPED_AT_CHECKOUT:
            return events
        at += self.minutes(MINUTES_CHECKOUT_BEFORE_TAP)
        events.append(self.step(EventType.TAPPED, shopper, offer, at))
        if self.rng.random() < SOLD_OUT_SHARE:
            events.append(self.step(EventType.SOLD_OUT, shopper, offer, at))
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
