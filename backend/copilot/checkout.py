"""Live purchase (DIF-10): a phone buys one unit and the projector sees it through a change stream.

One transaction takes one unit of stock and writes the order, or writes nothing: the
stock row is updated only while it still has an available unit (onHand - reserved), so
two phones can never sell the last coat twice. Every shopper step is appended to
checkout_events (seen, tapped, placed, sold out), the data behind conversion and
abandonment in Atlas Charts. All of it runs as checkout_app (see copilot/access.py).
"""

import logging
import random
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone

from pymongo import ReturnDocument
from pymongo.client_session import ClientSession
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError, PyMongoError

from copilot import db
from copilot.pricing import (
    REFERENCE_USD_PER_UNIT,
    REGION_CURRENCY,
    order_totals,
    to_usd,
    variant_cost,
    variant_price,
)
from copilot.store import TEXT_LOCALE, localized_names

log = logging.getLogger("copilot.checkout")

LIVE_DEMO = db.LIVE_DEMO  # marks what the audience bought; make stock-reset removes it
SYNTHETIC = "synthetic"  # fabricated history for Atlas Charts (scripts/synthetic_checkout.py)
LOW_STOCK_AT = 3  # available units at or below this: the projector shows the low-stock alert
# The one product on offer, and the warehouse that ships it in each region. Navy M of the
# Alder Wool Coat: 2 left in São Paulo, so two purchases show the alert and then "sold out".
OFFER_SKU = "PRD-0001-NVY-M"
OFFER_WAREHOUSE = {"LATAM": "WH-LATAM-SAO", "EU": "WH-EU-MAD", "US": "WH-US-EAST", "APAC": "WH-APAC-SIN"}
ORDER_NUMBERS = (200000, 999999)  # live orders: ORD-<6 digits>, above the seeded ORD-100xxx
ORDER_ID_ATTEMPTS = 3


class EventType:
    VIEWED = "product_viewed"
    ADDED_TO_CART = "add_to_cart"  # synthetic history only: the phone buys in one tap
    CHECKOUT_STARTED = "checkout_started"  # synthetic history only
    TAPPED = "buy_tapped"
    PLACED = "order_placed"
    SOLD_OUT = "sold_out"


@dataclass(frozen=True)
class Shopper:
    """Who is buying, as the server session knows it."""

    tenant: str
    session_id: str
    customer_id: str
    region: str
    locale: str
    # Where the session came from. The audience arrives by the QR Code on the projector.
    channel: str = "qr_code"
    utm_source: str = "demo-qr"
    # The customer's country (ISO 3166-1 alpha-2): the first field of the proposed shard key {location, customerId}.
    location: str = ""


@dataclass(frozen=True)
class Offer:
    product_id: str
    name: str
    sku: str
    color: str
    size: str
    price: float
    currency: str
    warehouse: str
    available: int
    category: str = ""
    unit_cost: float | None = None  # what the store paid, in the same currency; snapshot for margin charts
    names: dict[str, str] = field(default_factory=dict)  # the name per text locale; the order keeps `name`

    @property
    def stock_id(self) -> str:
        return f"{self.sku}@{self.warehouse}"

    @property
    def low_stock(self) -> bool:
        return self.available <= LOW_STOCK_AT

    def view(self, locale: str = "en") -> dict:
        """What the screen gets, with the name in the screen's language."""
        return {
            "product_id": self.product_id,
            "name": self.names.get(TEXT_LOCALE.get(locale, "en"), self.name),
            "sku": self.sku,
            "color": self.color,
            "size": self.size,
            "price": self.price,
            "currency": self.currency,
            "warehouse": self.warehouse,
            "available": self.available,
            "low_stock": self.low_stock,
        }


@dataclass(frozen=True)
class Purchase:
    order: dict | None  # None: sold out, nothing was written
    offer: Offer  # stock after the purchase

    @property
    def order_id(self) -> str | None:
        return self.order["_id"] if self.order else None


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def random_order_id() -> str:
    return f"ORD-{random.randint(*ORDER_NUMBERS)}"


def available(stock_row: dict) -> int:
    return stock_row["onHand"] - stock_row["reserved"]


def order_item(offer: Offer, qty: int = 1) -> dict:
    """One order line, with the category and the unit cost the margin charts need."""
    return {
        "productId": offer.product_id,
        "sku": offer.sku,
        "name": offer.name,
        "category": offer.category,
        "color": offer.color,
        "size": offer.size,
        "unitPrice": offer.price,
        "unitCost": offer.unit_cost,
        "qty": qty,
    }


def order_document(order_id: str, shopper: Shopper, offer: Offer, at: datetime) -> dict:
    """Same shape as a seeded order, plus source and updatedAt (the order-status Trigger filters on both)."""
    return order_of_items(order_id, shopper, [order_item(offer)], offer.currency, at)


def order_of_items(order_id: str, shopper: Shopper, items: list[dict], currency: str, at: datetime) -> dict:
    totals = order_totals(items, currency)
    totals["totalUsd"] = to_usd(totals["total"], REFERENCE_USD_PER_UNIT[currency])
    return {
        "_id": order_id,
        "tenantId": shopper.tenant,
        "customerId": shopper.customer_id,
        "region": shopper.region,
        **({"location": shopper.location} if shopper.location else {}),
        "status": "placed",
        "placedAt": at,
        "updatedAt": at,
        "items": items,
        "totals": totals,
        "coupon": None,
        "statusHistory": [{"status": "placed", "at": at}],
        "source": LIVE_DEMO,
    }


def event_document(event_type: str, shopper: Shopper, offer: Offer, at: datetime, source: str = LIVE_DEMO) -> dict:
    """One shopper step. No name, e-mail or message text: the session id and the fictional customer only."""
    return {
        "tenantId": shopper.tenant,
        "type": event_type,
        "sessionId": shopper.session_id,
        "customerId": shopper.customer_id,
        "region": shopper.region,
        "locale": shopper.locale,
        "productId": offer.product_id,
        "sku": offer.sku,
        "warehouse": offer.warehouse,
        "channel": shopper.channel,
        "utmSource": shopper.utm_source,
        "at": at,
        "source": source,
    }


def placed_event_document(shopper: Shopper, offer: Offer, order: dict, source: str = LIVE_DEMO) -> dict:
    event = event_document(EventType.PLACED, shopper, offer, order["placedAt"], source)
    return {
        **event,
        "orderId": order["_id"],
        "value": order["totals"]["total"],
        "currency": order["totals"]["currency"],
        "valueUsd": order["totals"].get("totalUsd"),
    }


class Checkout:
    """The live purchase, against the database of the checkout_app user."""

    def __init__(
        self,
        database: Database,
        clock: Callable[[], datetime] = utc_now,
        new_order_id: Callable[[], str] = random_order_id,
        on_event: Callable[[dict], None] = lambda event: None,
    ):
        self.database = database
        self.clock = clock
        self.new_order_id = new_order_id
        self.on_event = on_event  # the business metrics of Grafana (DIF-02) count each step

    def close(self) -> None:
        self.database.client.close()

    def offer(self, region: str) -> Offer | None:
        """The product on offer in a region, with its stock now. None when the region has no offer."""
        warehouse = OFFER_WAREHOUSE.get(region)
        product = self.database[db.PRODUCTS].find_one({"variants.sku": OFFER_SKU})
        stock = self.database[db.INVENTORY].find_one({"_id": f"{OFFER_SKU}@{warehouse}"}) if warehouse else None
        if product is None or stock is None:
            return None
        return offer_from(product, stock, REGION_CURRENCY[region])

    def record(self, event: dict) -> None:
        """Append a funnel step and count it in /metrics. A failed write is logged and never fails the purchase."""
        self.on_event(event)
        try:
            self.database[db.CHECKOUT_EVENTS].insert_one(event)
        except PyMongoError as error:
            log.warning("checkout event not saved (%s): %s", event["type"], type(error).__name__)

    def record_view(self, shopper: Shopper, offer: Offer) -> None:
        self.record(event_document(EventType.VIEWED, shopper, offer, self.clock()))

    def buy(self, shopper: Shopper, offer: Offer) -> Purchase:
        """Take one unit and write the order in one transaction; sold out writes nothing."""
        self.record(event_document(EventType.TAPPED, shopper, offer, self.clock()))
        for _ in range(ORDER_ID_ATTEMPTS):
            try:
                purchase = self.buy_once(shopper, offer)
                break
            except DuplicateKeyError:  # the random order number was taken: nothing was committed
                continue
        else:
            raise RuntimeError(f"no free order number after {ORDER_ID_ATTEMPTS} attempts")
        self.record_outcome(shopper, purchase)
        return purchase

    def buy_once(self, shopper: Shopper, offer: Offer) -> Purchase:
        client = self.database.client
        with client.start_session() as session:
            return session.with_transaction(lambda s: self.take_and_order(s, shopper, offer))

    def take_and_order(self, session: ClientSession, shopper: Shopper, offer: Offer) -> Purchase:
        now = self.clock()
        stock = self.database[db.INVENTORY].find_one_and_update(
            {"_id": offer.stock_id, "$expr": {"$gte": [{"$subtract": ["$onHand", "$reserved"]}, 1]}},
            {"$inc": {"onHand": -1}, "$set": {"updatedAt": now}},
            return_document=ReturnDocument.AFTER,
            session=session,
        )
        if stock is None:
            return Purchase(order=None, offer=with_available(offer, 0))
        order = order_document(self.new_order_id(), shopper, offer, now)
        self.database[db.ORDERS].insert_one(order, session=session)
        return Purchase(order=order, offer=with_available(offer, available(stock)))

    def record_outcome(self, shopper: Shopper, purchase: Purchase) -> None:
        if purchase.order is None:
            self.record(event_document(EventType.SOLD_OUT, shopper, purchase.offer, self.clock()))
        else:
            self.record(placed_event_document(shopper, purchase.offer, purchase.order))


def offer_from(product: dict, stock: dict, currency: str) -> Offer:
    """The variant of a stock row, priced in the currency the shopper pays in."""
    variant = next(v for v in product["variants"] if v["sku"] == stock["sku"])
    return Offer(
        product_id=product["_id"],
        name=product["name"],
        sku=variant["sku"],
        color=variant["color"],
        size=variant["size"],
        price=variant_price(variant, currency),
        currency=currency,
        warehouse=stock["warehouse"],
        available=max(available(stock), 0),
        category=product.get("category", ""),
        unit_cost=variant_cost(variant, currency),
        names=localized_names(product),
    )


def with_available(offer: Offer, units: int) -> Offer:
    return replace(offer, available=max(units, 0))
