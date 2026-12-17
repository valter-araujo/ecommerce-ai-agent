"""The store's cart (F2): several products bought in one transaction, or none of them.

Each line takes its units from the shopper's region, from the warehouse with the most available
units. The transaction updates every stock row only while it still has the units and then
writes the order: if any line runs out on the way, MongoDB aborts and nothing was taken. The
funnel steps (added to cart, checkout started, tapped, placed, sold out) go to checkout_events
like the one-tap purchase of the phone. Runs as checkout_app (see copilot/access.py).
"""

from collections.abc import Iterable
from dataclasses import dataclass, field

from pymongo import ReturnDocument
from pymongo.client_session import ClientSession
from pymongo.errors import DuplicateKeyError

from copilot import db
from copilot.checkout import (
    ORDER_ID_ATTEMPTS,
    Checkout,
    EventType,
    Offer,
    Shopper,
    available,
    event_document,
    offer_from,
    order_item,
    order_of_items,
    placed_event_document,
    with_available,
)
from copilot.pricing import REGION_CURRENCY

MAX_LINES = 6  # the audience shares one stock: a cart holds a handful of products...
MAX_QTY = 3  # ...and a few units of each


@dataclass(frozen=True)
class CartLine:
    """What the shopper asked for: a product in one color and size."""

    product_id: str
    color: str
    size: str
    qty: int = 1


@dataclass(frozen=True)
class CartPurchase:
    order: dict | None  # None: nothing was written
    sold_out: list[CartLine] = field(default_factory=list)  # the lines without units in the region
    lines: list[Offer] = field(default_factory=list)  # stock after the purchase, one per line

    @property
    def order_id(self) -> str | None:
        return self.order["_id"] if self.order else None


class SoldOutDuringCheckout(Exception):
    """A line lost its units between the check and the transaction; MongoDB aborts the transaction."""

    def __init__(self, line: CartLine):
        super().__init__(line.product_id)
        self.line = line


class CartCheckout:
    """The cart's purchase, on the database and the funnel of the phone's Checkout."""

    def __init__(self, checkout: Checkout):
        self.checkout = checkout
        self.database = checkout.database

    def record_step(self, event_type: str, shopper: Shopper, line: CartLine) -> None:
        """Added to cart or checkout started; a product the region does not sell is ignored."""
        offer = self.offer_for(shopper.region, line)
        if offer is not None:
            self.checkout.record(event_document(event_type, shopper, offer, self.checkout.clock()))

    def buy(self, shopper: Shopper, lines: list[CartLine]) -> CartPurchase:
        """All lines in one transaction, or none: sold out writes nothing and says which lines."""
        offers = [self.offer_for(shopper.region, line) for line in lines]
        first = next((offer for offer in offers if offer is not None), None)
        if first is not None:  # one tap per purchase, like the phone, so the funnel stays comparable
            self.record_event(EventType.TAPPED, shopper, first)
        missing = [line for line, offer in zip(lines, offers) if offer is None or offer.available < line.qty]
        if missing:
            return self.sold_out(shopper, missing, offers)
        for _ in range(ORDER_ID_ATTEMPTS):
            try:
                purchase = self.buy_once(shopper, lines, offers)
                break
            except DuplicateKeyError:  # the random order number was taken: nothing was committed
                continue
            except SoldOutDuringCheckout as lost:
                return self.sold_out(shopper, [lost.line], offers)
        else:
            raise RuntimeError(f"no free order number after {ORDER_ID_ATTEMPTS} attempts")
        self.checkout.record(placed_event_document(shopper, purchase.lines[0], purchase.order))
        return purchase

    def buy_once(self, shopper: Shopper, lines: list[CartLine], offers: list[Offer]) -> CartPurchase:
        with self.database.client.start_session() as session:
            return session.with_transaction(lambda s: self.take_and_order(s, shopper, lines, offers))

    def take_and_order(
        self, session: ClientSession, shopper: Shopper, lines: list[CartLine], offers: list[Offer]
    ) -> CartPurchase:
        now = self.checkout.clock()
        after = []
        for line, offer in zip(lines, offers):
            stock = self.database[db.INVENTORY].find_one_and_update(
                {"_id": offer.stock_id, "$expr": {"$gte": [{"$subtract": ["$onHand", "$reserved"]}, line.qty]}},
                {"$inc": {"onHand": -line.qty}, "$set": {"updatedAt": now}},
                return_document=ReturnDocument.AFTER,
                session=session,
            )
            if stock is None:
                raise SoldOutDuringCheckout(line)  # leaving the callback aborts the transaction
            after.append(with_available(offer, available(stock)))
        items = [order_item(offer, line.qty) for line, offer in zip(lines, offers)]
        order = order_of_items(self.checkout.new_order_id(), shopper, items, offers[0].currency, now)
        self.database[db.ORDERS].insert_one(order, session=session)
        return CartPurchase(order=order, lines=after)

    def sold_out(self, shopper: Shopper, missing: list[CartLine], offers: list[Offer | None]) -> CartPurchase:
        for offer in offers:
            if offer is not None and any(line.product_id == offer.product_id for line in missing):
                self.record_event(EventType.SOLD_OUT, shopper, offer)
        return CartPurchase(order=None, sold_out=missing)

    def record_event(self, event_type: str, shopper: Shopper, offer: Offer) -> None:
        self.checkout.record(event_document(event_type, shopper, offer, self.checkout.clock()))

    def offer_for(self, region: str, line: CartLine) -> Offer | None:
        """The line's variant at the region's warehouse with the most units. None: not sold in the region."""
        product = self.database[db.PRODUCTS].find_one({"_id": line.product_id})
        variant = variant_of(product, line.color, line.size) if product else None
        if variant is None or region not in REGION_CURRENCY:
            return None
        rows = self.database[db.INVENTORY].find({"sku": variant["sku"], "region": region})
        stock = best_stock(rows)
        return offer_from(product, stock, REGION_CURRENCY[region]) if stock else None


def variant_of(product: dict, color: str, size: str) -> dict | None:
    return next((v for v in product.get("variants", []) if v["color"] == color and v["size"] == size), None)


def best_stock(rows: Iterable[dict]) -> dict | None:
    """The stock row with the most available units; ties go to the first warehouse by id."""
    return max(sorted(rows, key=lambda row: row["_id"]), key=available, default=None)


def valid_lines(lines: list[CartLine]) -> list[CartLine]:
    """Merges repeated variants and enforces the cart limits. ValueError names what is wrong."""
    merged: dict[tuple[str, str, str], int] = {}
    for line in lines:
        if line.qty < 1:
            raise ValueError("quantity must be at least 1")
        key = (line.product_id, line.color, line.size)
        merged[key] = merged.get(key, 0) + line.qty
    if not merged:
        raise ValueError("the cart is empty")
    if len(merged) > MAX_LINES:
        raise ValueError(f"at most {MAX_LINES} products per order")
    if any(qty > MAX_QTY for qty in merged.values()):
        raise ValueError(f"at most {MAX_QTY} units of each product")
    return [CartLine(product_id, color, size, qty) for (product_id, color, size), qty in merged.items()]
