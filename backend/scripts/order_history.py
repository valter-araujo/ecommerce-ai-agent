"""Make the seeded order history look like a real store's.

generate_data draws the base orders; the functions here reshape them with their own random
generators, so the values drawn before them never move. The orders of the customers that the
demo script names (STAGE_CUSTOMERS) are never touched: the smoke test, the scene and the
suggested questions on screen depend on their exact ids, dates, items and status.
"""

import random
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta

from copilot.pricing import order_totals

# Customers named by scripts/smoke.py, scripts/scene.py and frontend/src/demoStories.ts.
STAGE_CUSTOMERS = frozenset({"CUS-0001", "CUS-0002", "CUS-0003", "CUS-0004", "CUS-0020"})
# Chance that a buyer comes back, and how many orders a returning buyer places. With 0.40 about 31% of the
# buyers end up with more than one order (tests/test_data.py), inside the 25-35% of a real apparel store.
REPEAT_BUYER_SHARE = 0.40
ORDERS_OF_A_REPEAT_BUYER = (2, 4)


# Days the store promises from shipping to the door, per region; the shipment's eta.
PROMISED_TRANSIT_DAYS = {"US": 4, "EU": 4, "LATAM": 7, "APAC": 6}
# Plausible ranges, not measured: hours to start picking, days in the warehouse, and late deliveries.
DAYS_TO_PROCESSING = (0.05, 0.8)
DAYS_IN_WAREHOUSE = (0.4, 2.5)
ON_TIME_SHARE_OF_PROMISE = (0.5, 1.0)  # an on-time parcel takes 50-100% of the promised days
LATE_SHARE = 0.12
DAYS_LATE = (0.5, 4.0)
DAYS_TO_ASK_FOR_A_RETURN = (2.0, 12.0)


# Why apparel comes back, with plausible weights (not measured).
RETURN_REASONS = {
    "size_too_small": 24,
    "size_too_large": 22,
    "changed_mind": 18,
    "not_as_described": 14,
    "damaged": 10,
    "quality": 8,
    "arrived_late": 4,
}


@dataclass(frozen=True)
class Coupon:
    """Coupon code, discount on the subtotal, and the chance an eligible order uses it (invented)."""

    code: str
    rate: float
    uptake: float


WELCOME = Coupon("WELCOME10", 0.10, 0.35)  # the customer's first order
PLUS = Coupon("PLUS20", 0.20, 0.25)  # customers on the plus tier
HOLIDAY = Coupon("XMAS15", 0.15, 0.30)  # orders placed in December


def is_stage_order(order: dict) -> bool:
    return order["customerId"] in STAGE_CUSTOMERS


def assign_buyers(rng: random.Random, orders: list[dict], customers: list[dict]) -> None:
    """Give the orders of non-stage customers to customers of the same region.

    Most buyers place one order and about REPEAT_BUYER_SHARE come back; some customers never buy.
    The region stays, so the items, prices and currency of each order stay valid.
    """
    by_region = defaultdict(list)
    for order in orders:
        if not is_stage_order(order):
            by_region[order["region"]].append(order)
    for region, region_orders in by_region.items():
        pool = [c for c in customers if c["region"] == region and c["_id"] not in STAGE_CUSTOMERS]
        buyers = buyer_slots(rng, pool, len(region_orders))
        for order, customer in zip(region_orders, buyers):
            order["customerId"] = customer["_id"]


def buyer_slots(rng: random.Random, pool: list[dict], orders: int) -> list[dict]:
    """One customer per order, shuffled: one-time buyers and repeat buyers; leftovers go to repeat buyers."""
    pool = rng.sample(pool, k=len(pool))
    slots, repeat_buyers = [], []
    for customer in pool:
        if len(slots) == orders:
            break
        if rng.random() < REPEAT_BUYER_SHARE:
            repeat_buyers.append(customer)
            slots += [customer] * min(rng.randint(*ORDERS_OF_A_REPEAT_BUYER), orders - len(slots))
        else:
            slots.append(customer)
    extra = repeat_buyers or pool
    while len(slots) < orders:
        slots.append(extra[len(slots) % len(extra)])
    rng.shuffle(slots)
    return slots


def retime_orders(rng: random.Random, orders: list[dict], now: datetime) -> None:
    """Varied processing, shipping and delivery times, with some deliveries later than promised.

    Cancelled orders and stage orders keep their history. The status of the others is the last
    step that already happened by `now`; an order drawn as a return stays delivered until the
    customer's request date has come.
    """
    for order in orders:
        if is_stage_order(order) or order["status"] == "cancelled":
            continue
        steps = order_timeline(rng, order)
        if order["status"] != "return_requested":
            steps.pop("return_requested")
        happened = [{"status": status, "at": at} for status, at in steps.items() if at <= now]
        order["statusHistory"] = happened
        order["status"] = happened[-1]["status"]


def order_timeline(rng: random.Random, order: dict) -> dict[str, datetime]:
    placed = order["placedAt"]
    processing = placed + days(rng, DAYS_TO_PROCESSING)
    shipped = processing + days(rng, DAYS_IN_WAREHOUSE)
    promise = PROMISED_TRANSIT_DAYS[order["region"]]
    if rng.random() < LATE_SHARE:
        transit = timedelta(days=promise) + days(rng, DAYS_LATE)
    else:
        transit = timedelta(days=promise * rng.uniform(*ON_TIME_SHARE_OF_PROMISE))
    delivered = shipped + transit
    return {
        "placed": placed,
        "processing": processing,
        "shipped": shipped,
        "delivered": delivered,
        "return_requested": delivered + days(rng, DAYS_TO_ASK_FOR_A_RETURN),
    }


def days(rng: random.Random, span: tuple[float, float]) -> timedelta:
    """A random duration, rounded to the minute so the dates read naturally."""
    return timedelta(minutes=round(rng.uniform(*span) * 24 * 60))


def apply_coupons(rng: random.Random, orders: list[dict], customers: list[dict]) -> None:
    """Some non-stage orders use one coupon; their totals are worked out again with the discount."""
    tier = {customer["_id"]: customer["tier"] for customer in customers}
    seen_customers = set()
    for order in sorted(orders, key=lambda o: o["placedAt"]):
        first_order = order["customerId"] not in seen_customers
        seen_customers.add(order["customerId"])
        if is_stage_order(order):
            continue
        coupon = pick_coupon(rng, order, first_order, tier[order["customerId"]])
        if coupon:
            order["coupon"] = coupon.code
            order["totals"] = order_totals(order["items"], order["totals"]["currency"], coupon.rate)


def pick_coupon(rng: random.Random, order: dict, first_order: bool, tier: str) -> Coupon | None:
    eligible = []
    if first_order:
        eligible.append(WELCOME)
    if tier == "plus":
        eligible.append(PLUS)
    if order["placedAt"].month == 12:
        eligible.append(HOLIDAY)
    for coupon in eligible:
        if rng.random() < coupon.uptake:
            return coupon
    return None


def describe_returns(rng: random.Random, orders: list[dict]) -> None:
    """order.return = {reason, refundAmount, at} on every order with a return request.

    The refund is what the customer paid for the goods: the total without shipping.
    """
    for order in orders:
        if order["status"] != "return_requested":
            continue
        requested_at = next(step["at"] for step in order["statusHistory"] if step["status"] == "return_requested")
        totals = order["totals"]
        order["return"] = {
            "reason": rng.choices(list(RETURN_REASONS), weights=list(RETURN_REASONS.values()))[0],
            "refundAmount": round(totals["total"] - totals["shipping"], 2),
            "currency": totals["currency"],
            "at": requested_at,
        }
