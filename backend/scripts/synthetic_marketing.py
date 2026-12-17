"""Daily marketing spend per region and channel, and daily exchange rates to US dollars.

Invented numbers for Atlas Charts (ROAS, revenue in one currency); not market data. Spend is a
share of each region's seeded revenue, split across the paid channels of checkout_events.
"""

import random
from collections import defaultdict
from datetime import datetime, timedelta

SYNTHETIC = "synthetic"
SPEND_SHARE_OF_REVENUE = 0.15
# Paid channels and their share of the budget; the same names as checkout_events.channel.
CHANNEL_BUDGET = {"paid_search": 0.50, "paid_social": 0.30, "affiliate": 0.15, "email": 0.05}
DAILY_NOISE = (0.8, 1.2)
DECEMBER_PUSH = 1.3  # holiday campaigns
# US dollars per unit of each currency on the first day, and the daily random walk (invented).
USD_PER_UNIT = {"USD": 1.0, "EUR": 1.08, "BRL": 0.185, "SGD": 0.75}
DAILY_FX_MOVE = 0.003


def days_between(first: datetime, last: datetime) -> list[datetime]:
    start = first.replace(hour=0, minute=0, second=0, microsecond=0)
    return [start + timedelta(days=n) for n in range((last - start).days + 1)]


def make_marketing_spend(rng: random.Random, orders: list[dict], tenant: str) -> list[dict]:
    """One document per day, region and paid channel, in the region's currency."""
    revenue, currency = defaultdict(float), {}
    for order in orders:
        revenue[order["region"]] += order["totals"]["total"]
        currency[order["region"]] = order["totals"]["currency"]
    days = days_between(min(o["placedAt"] for o in orders), max(o["placedAt"] for o in orders))
    spend = []
    for day in days:
        push = DECEMBER_PUSH if day.month == 12 else 1.0
        for region in sorted(revenue):
            daily_budget = revenue[region] * SPEND_SHARE_OF_REVENUE / len(days)
            for channel, share in CHANNEL_BUDGET.items():
                amount = daily_budget * share * push * rng.uniform(*DAILY_NOISE)
                spend.append(
                    {
                        "_id": f"MKT-{day:%Y-%m-%d}-{region}-{channel}",
                        "tenantId": tenant,
                        "date": day,
                        "region": region,
                        "channel": channel,
                        "amount": round(amount, 2),
                        "currency": currency[region],
                        "source": SYNTHETIC,
                    }
                )
    return spend


def make_fx_rates(rng: random.Random, first: datetime, last: datetime) -> list[dict]:
    """One document per day and currency: usdPerUnit, a small random walk from USD_PER_UNIT."""
    rates = dict(USD_PER_UNIT)
    documents = []
    for day in days_between(first, last):
        for code in sorted(rates):
            if code != "USD":
                rates[code] *= 1 + rng.gauss(0, DAILY_FX_MOVE)
            documents.append(
                {
                    "_id": f"FX-{day:%Y-%m-%d}-{code}",
                    "date": day,
                    "currency": code,
                    "usdPerUnit": round(rates[code], 5),
                    "source": SYNTHETIC,
                }
            )
    return documents
