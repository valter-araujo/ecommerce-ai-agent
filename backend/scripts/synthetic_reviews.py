"""Product reviews (rating only, no text) for delivered orders, so Atlas Charts can rank products.

No review text and no name: the product, the order, the fictional customer, a rating from 1 to 5
and the date. Weights are plausible for apparel, not measured; returned orders rate lower.
"""

import random
from datetime import datetime, timedelta

REVIEW_SHARE = 0.25  # of the delivered items, how many get a review
RATING_WEIGHTS = {5: 45, 4: 28, 3: 12, 2: 7, 1: 8}
RATING_WEIGHTS_AFTER_RETURN = {5: 5, 4: 15, 3: 25, 2: 25, 1: 30}
DAYS_AFTER_DELIVERY = (1.0, 10.0)
REVIEWED_STATUSES = ("delivered", "return_requested")


def make_reviews(rng: random.Random, orders: list[dict], now: datetime) -> list[dict]:
    reviews = []
    for order in orders:
        if order["status"] not in REVIEWED_STATUSES:
            continue
        delivered = next(step["at"] for step in order["statusHistory"] if step["status"] == "delivered")
        weights = RATING_WEIGHTS_AFTER_RETURN if order["status"] == "return_requested" else RATING_WEIGHTS
        for item in order["items"]:
            if rng.random() >= REVIEW_SHARE:
                continue
            at = delivered + timedelta(days=rng.uniform(*DAYS_AFTER_DELIVERY))
            if at <= now:
                reviews.append(
                    review(len(reviews) + 1, order, item, rng.choices(list(weights), list(weights.values()))[0], at)
                )
    return reviews


def review(number: int, order: dict, item: dict, rating: int, at: datetime) -> dict:
    return {
        "_id": f"REV-{number:05d}",
        "tenantId": order["tenantId"],
        "productId": item["productId"],
        "sku": item["sku"],
        "category": item["category"],
        "orderId": order["_id"],
        "customerId": order["customerId"],
        "region": order["region"],
        "rating": rating,
        "at": at.replace(second=0, microsecond=0),
        "source": "synthetic",
    }
