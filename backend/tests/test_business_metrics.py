"""Business band (DIF-02): the synthetic funnel keeps the seeded rates, the live purchase counts as source=live."""

import random

from copilot.business_metrics import BusinessMetrics, Step
from copilot.checkout import EventType
from copilot.metrics import UNKNOWN
from copilot.traffic import CONVERSION, SyntheticShoppers, catalogue_prices


def total(metrics: BusinessMetrics, name: str, **labels) -> float:
    """Sum of a counter over every series that has these labels."""
    value = 0.0
    for family in metrics.registry.collect():
        for sample in family.samples:
            if sample.name == name and all(sample.labels.get(k) == v for k, v in labels.items()):
                value += sample.value
    return value


def test_synthetic_funnel_keeps_the_seeded_rates():
    metrics = BusinessMetrics()
    shoppers = SyntheticShoppers(metrics, catalogue_prices(), random.Random(7))
    for _ in range(20_000):
        shoppers.visit()
    viewed = total(metrics, "retail_funnel_steps_total", source="synthetic", step=Step.VIEWED)
    cart = total(metrics, "retail_funnel_steps_total", source="synthetic", step=Step.ADDED_TO_CART)
    placed = total(metrics, "retail_funnel_steps_total", source="synthetic", step=Step.PLACED)
    orders = total(metrics, "retail_orders_total", source="synthetic")
    assert viewed == 20_000
    assert abs(placed / viewed - CONVERSION) < 0.006
    assert 0.10 < cart / viewed < 0.14
    assert orders == placed
    assert total(metrics, "retail_revenue_usd_total", source="synthetic") > orders * 10
    assert total(metrics, "retail_orders_total", source="synthetic", customer_type="returning") > 0


def test_a_tick_plays_the_fraction_as_one_more_visitor_sometimes():
    metrics = BusinessMetrics()
    shoppers = SyntheticShoppers(metrics, [50.0], random.Random(1))
    played = sum(shoppers.tick(2.5) for _ in range(1000))
    assert 2400 < played < 2600


def test_live_purchase_events_count_as_live_with_their_value():
    metrics = BusinessMetrics()
    metrics.record_checkout_event({"type": EventType.VIEWED, "region": "LATAM", "source": "live-demo"})
    metrics.record_checkout_event({"type": EventType.TAPPED, "region": "LATAM", "source": "live-demo"})
    metrics.record_checkout_event(
        {"type": EventType.PLACED, "region": "LATAM", "source": "live-demo", "valueUsd": 41.5, "customerId": "CUS-0020"}
    )
    assert total(metrics, "retail_funnel_steps_total", source="live", region="LATAM", step=Step.VIEWED) == 1
    assert total(metrics, "retail_orders_total", source="live", customer_type="demo") == 1
    assert total(metrics, "retail_revenue_usd_total", source="live") == 41.5


def test_unknown_values_never_open_series_and_never_raise():
    metrics = BusinessMetrics()
    metrics.record_checkout_event({"type": "teleported", "region": "MARS", "source": "elsewhere"})
    metrics.record_checkout_event({"type": EventType.PLACED, "valueUsd": -1})
    assert total(metrics, "retail_funnel_steps_total", source=UNKNOWN, region=UNKNOWN, step=UNKNOWN) == 1
