"""One row per day, region and marketing channel: sessions, orders, revenue, spend, new customers.

Atlas Charts cannot join collections in a chart query, so ROAS (revenueUsd / spendUsd) and CAC
(spendUsd / newCustomers) need both sides in one document. Built by make seed from the synthetic
funnel (checkout_events), the seeded orders and marketing_spend; marked source="synthetic".
What the audience buys live is not in it.
"""

from collections import defaultdict
from datetime import datetime

from copilot.checkout import SYNTHETIC, EventType

COUNTERS = ("sessions", "orders", "revenueUsd", "spendUsd", "newCustomers")


def day_of(at: datetime) -> datetime:
    return at.replace(hour=0, minute=0, second=0, microsecond=0)


def first_orders(orders: list[dict]) -> set[str]:
    """The id of each customer's first order."""
    first = {}
    for order in sorted(orders, key=lambda o: o["placedAt"]):
        first.setdefault(order["customerId"], order["_id"])
    return set(first.values())


def build_channel_daily(events: list[dict], orders: list[dict], marketing_spend: list[dict], tenant: str) -> list[dict]:
    rows = defaultdict(lambda: dict.fromkeys(COUNTERS, 0))
    new_customer_orders = first_orders(orders)
    for event in events:
        row = rows[(day_of(event["at"]), event["region"], event["channel"])]
        if event["type"] == EventType.VIEWED:
            row["sessions"] += 1
        elif event["type"] == EventType.PLACED:
            row["orders"] += 1
            row["revenueUsd"] += event["valueUsd"]
            row["newCustomers"] += event["orderId"] in new_customer_orders
    for spend in marketing_spend:
        rows[(day_of(spend["date"]), spend["region"], spend["channel"])]["spendUsd"] += spend["amountUsd"]
    return [document(key, counters, tenant) for key, counters in sorted(rows.items())]


def document(key: tuple, counters: dict, tenant: str) -> dict:
    day, region, channel = key
    return {
        "_id": f"CHD-{day:%Y-%m-%d}-{region}-{channel}",
        "tenantId": tenant,
        "date": day,
        "region": region,
        "channel": channel,
        **counters,
        "revenueUsd": round(counters["revenueUsd"], 2),
        "spendUsd": round(counters["spendUsd"], 2),
        "source": SYNTHETIC,
    }
