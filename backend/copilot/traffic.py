"""Synthetic shopper traffic for the business band of Grafana (DIF-02). Writes nothing to Atlas.

Every few seconds it plays a handful of visitors through the funnel with the rates of the
seeded data (scripts/synthetic_checkout.py: about 12% add to cart, 6% start checkout, 4% buy)
and the region mix of the business case (US 40%, EU 40%, LATAM 10%, APAC 10%), and counts
them with source="synthetic". Order values come from the catalogue prices (1 or 2 items).
These are fabricated numbers with plausible rates, never measurements; the label says so.

Run: python -m copilot.traffic (the `traffic` service of docker-compose.vps.yml).
"""

import json
import logging
import os
import random
import time
from dataclasses import dataclass
from pathlib import Path

from prometheus_client import start_http_server

from copilot.business_metrics import BusinessMetrics, CustomerType, Source, Step

log = logging.getLogger("copilot.traffic")

PRODUCTS_FILE = Path(__file__).resolve().parent.parent / "data" / "seed" / "products.json"
# Same rates as scripts/synthetic_checkout.py (CART_RATE, CHECKOUT_RATE, CONVERSION) and the region mix of
# scripts/generate_data.py; copied, not imported, because scripts/ is not part of the API image.
CART_RATE = 0.12
CHECKOUT_RATE = 0.06
CONVERSION = 0.04
TAPPED_AT_CHECKOUT = 0.5  # of the checkouts without an order, how many tapped Buy before leaving
SOLD_OUT_SHARE = 0.3  # of those, how many hit "sold out"
RETURNING_SHARE = 0.31  # buyers with an earlier order (31.1% in the seeded data, docs/dados-sinteticos.md)
REGION_WEIGHTS = {"US": 40, "EU": 40, "LATAM": 10, "APAC": 10}
MAX_ITEMS = 2


@dataclass(frozen=True)
class TrafficSettings:
    visitors_per_minute: float = 30.0  # about 43 thousand a day: enough for steady rates in a 15-minute window
    tick_seconds: float = 5.0
    port: int = 9465
    seed: int | None = None

    @classmethod
    def from_env(cls) -> "TrafficSettings":
        return cls(
            visitors_per_minute=float(os.environ.get("TRAFFIC_VISITORS_PER_MINUTE", cls.visitors_per_minute)),
            tick_seconds=float(os.environ.get("TRAFFIC_TICK_SECONDS", cls.tick_seconds)),
            port=int(os.environ.get("TRAFFIC_METRICS_PORT", cls.port)),
        )


class SyntheticShoppers:
    def __init__(self, metrics: BusinessMetrics, prices: list[float], rng: random.Random):
        self.metrics = metrics
        self.prices = prices
        self.rng = rng

    def visit(self) -> None:
        """One visitor, from the product page to the order or to the step where they left."""
        region = self.rng.choices(list(REGION_WEIGHTS), weights=list(REGION_WEIGHTS.values()))[0]
        self.metrics.step(Source.SYNTHETIC, region, Step.VIEWED)
        draw = self.rng.random()
        if draw >= CART_RATE:
            return
        self.metrics.step(Source.SYNTHETIC, region, Step.ADDED_TO_CART)
        if draw >= CHECKOUT_RATE:
            return
        self.metrics.step(Source.SYNTHETIC, region, Step.CHECKOUT_STARTED)
        if draw < CONVERSION:
            self.buy(region)
        else:
            self.leave_at_checkout(region)

    def buy(self, region: str) -> None:
        self.metrics.step(Source.SYNTHETIC, region, Step.TAPPED)
        customer = CustomerType.RETURNING if self.rng.random() < RETURNING_SHARE else CustomerType.NEW
        value = sum(self.rng.choice(self.prices) for _ in range(self.rng.randint(1, MAX_ITEMS)))
        self.metrics.order(Source.SYNTHETIC, region, customer, round(value, 2))

    def leave_at_checkout(self, region: str) -> None:
        if self.rng.random() >= TAPPED_AT_CHECKOUT:
            return
        self.metrics.step(Source.SYNTHETIC, region, Step.TAPPED)
        if self.rng.random() < SOLD_OUT_SHARE:
            self.metrics.step(Source.SYNTHETIC, region, Step.SOLD_OUT)

    def tick(self, visitors_per_tick: float) -> int:
        """Play the visitors of one tick; the fraction becomes one more visitor with that probability."""
        count = int(visitors_per_tick) + (1 if self.rng.random() < visitors_per_tick % 1 else 0)
        for _ in range(count):
            self.visit()
        return count


def catalogue_prices(path: Path = PRODUCTS_FILE) -> list[float]:
    products = json.loads(path.read_text())
    return [variant["price"] for product in products for variant in product["variants"]]


def run(settings: TrafficSettings) -> None:
    metrics = BusinessMetrics()
    shoppers = SyntheticShoppers(metrics, catalogue_prices(), random.Random(settings.seed))
    start_http_server(settings.port, registry=metrics.registry)
    log.info("synthetic traffic: %s visitors/min, metrics on :%s", settings.visitors_per_minute, settings.port)
    visitors_per_tick = settings.visitors_per_minute * settings.tick_seconds / 60
    while True:
        shoppers.tick(visitors_per_tick)
        time.sleep(settings.tick_seconds)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    run(TrafficSettings.from_env())
