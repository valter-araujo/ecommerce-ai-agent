"""Make the seeded order history look like a real store's.

generate_data draws the base orders; the functions here reshape them with their own random
generators, so the values drawn before them never move. The orders of the customers that the
demo script names (STAGE_CUSTOMERS) are never touched: the smoke test, the scene and the
suggested questions on screen depend on their exact ids, dates, items and status.
"""

import random
from collections import defaultdict

# Customers named by scripts/smoke.py, scripts/scene.py and frontend/src/demoStories.ts.
STAGE_CUSTOMERS = frozenset({"CUS-0001", "CUS-0002", "CUS-0003", "CUS-0004", "CUS-0020"})
# Chance that a buyer comes back, and how many orders a returning buyer places. With 0.40 about 31% of the
# buyers end up with more than one order (tests/test_data.py), inside the 25-35% of a real apparel store.
REPEAT_BUYER_SHARE = 0.40
ORDERS_OF_A_REPEAT_BUYER = (2, 4)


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
