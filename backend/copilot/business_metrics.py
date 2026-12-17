"""Business metrics of the store (DIF-02, band 1): the shopper funnel, orders and revenue.

Two sources write the same series, told apart by the `source` label, so a chart never mixes
fabricated traffic with what the audience does on stage:
- source="synthetic": copilot.traffic, a generator that writes nothing to Atlas;
- source="live": the live purchase on the phone (copilot.checkout), from each checkout event.

Derived in Grafana: conversion = order_placed / product_viewed; cart abandonment =
1 - order_placed / add_to_cart; average order value = revenue / orders; revenue per visitor =
revenue / product_viewed; returning share = orders{customer_type="returning"} / orders.
A visitor is a session that saw a product (the live API records that once per session).
"""

import logging

from prometheus_client import CollectorRegistry, Counter

from copilot.checkout import EventType
from copilot.metrics import UNKNOWN, allowed
from copilot.pricing import REGION_CURRENCY

log = logging.getLogger("copilot.business_metrics")

PREFIX = "retail"


class Source:
    SYNTHETIC = "synthetic"
    LIVE = "live"


class Step:
    """Funnel steps, in order. The live purchase has no cart or checkout screen: it goes from view to Buy."""

    VIEWED = EventType.VIEWED
    ADDED_TO_CART = "add_to_cart"
    CHECKOUT_STARTED = "checkout_started"
    TAPPED = EventType.TAPPED
    PLACED = EventType.PLACED
    SOLD_OUT = EventType.SOLD_OUT


class CustomerType:
    NEW = "new"
    RETURNING = "returning"
    DEMO = "demo"  # a live purchase by one of the stage customers, who all have earlier orders


SOURCES = frozenset({Source.SYNTHETIC, Source.LIVE})
REGIONS = frozenset(REGION_CURRENCY)
STEPS = frozenset({Step.VIEWED, Step.ADDED_TO_CART, Step.CHECKOUT_STARTED, Step.TAPPED, Step.PLACED, Step.SOLD_OUT})
CUSTOMER_TYPES = frozenset({CustomerType.NEW, CustomerType.RETURNING, CustomerType.DEMO})
LIVE_SOURCES = {"live-demo": Source.LIVE}  # checkout_events source -> metrics source


class BusinessMetrics:
    def __init__(self, registry: CollectorRegistry | None = None):
        self.registry = registry or CollectorRegistry()
        self.funnel = Counter(
            f"{PREFIX}_funnel_steps",
            "Shopper funnel steps (product_viewed = one visitor).",
            ["source", "region", "step"],
            registry=self.registry,
        )
        self.orders = Counter(
            f"{PREFIX}_orders",
            "Orders placed, by new or returning customer.",
            ["source", "region", "customer_type"],
            registry=self.registry,
        )
        self.revenue = Counter(
            f"{PREFIX}_revenue_usd",
            "Order totals in US dollars (reference rates of copilot.pricing).",
            ["source", "region"],
            registry=self.registry,
        )

    def step(self, source: str, region: str, step: str) -> None:
        self.funnel.labels(
            source=allowed(source, SOURCES), region=allowed(region, REGIONS), step=allowed(step, STEPS)
        ).inc()

    def order(self, source: str, region: str, customer_type: str, value_usd: float) -> None:
        source, region = allowed(source, SOURCES), allowed(region, REGIONS)
        self.step(source, region, Step.PLACED)
        self.orders.labels(source=source, region=region, customer_type=allowed(customer_type, CUSTOMER_TYPES)).inc()
        self.revenue.labels(source=source, region=region).inc(value_usd)

    def record_checkout_event(self, event: dict) -> None:
        """Count one checkout_events document of the live purchase. Never raises: a metrics bug must not fail a
        purchase. Synthetic seed events are never passed here."""
        try:
            self._record_checkout_event(event)
        except Exception as error:  # noqa: BLE001 - observability never stops the product
            log.warning("checkout event not counted in metrics: %s", type(error).__name__)

    def _record_checkout_event(self, event: dict) -> None:
        source = LIVE_SOURCES.get(event.get("source"), UNKNOWN)
        if event.get("type") == Step.PLACED:
            self.order(source, event.get("region"), CustomerType.DEMO, event.get("valueUsd") or 0.0)
        else:
            self.step(source, event.get("region"), event.get("type"))
