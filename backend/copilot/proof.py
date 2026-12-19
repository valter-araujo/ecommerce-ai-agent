"""Two proofs for a relational audience, on the live database, that leave nothing behind.

schema_refusals: the database itself refuses orders that break copilot/validation.py.
rollback_proof: a cart whose second line runs out mid-transaction; the first line's unit,
already taken inside the transaction, is back after the abort.

Both run as checkout_app, the user of the store's purchase, and every write happens inside a
transaction that ends in an abort: nothing is committed, whatever happens.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from pymongo.client_session import ClientSession
from pymongo.database import Database
from pymongo.errors import WriteError

from copilot import db
from copilot.cart import CartCheckout, CartLine, SoldOutDuringCheckout
from copilot.checkout import Checkout, Offer, Shopper, available
from copilot.validation import rule_failures

DOCUMENT_FAILED_VALIDATION = 121  # server error code
PROOF_SESSION = "proof"
PROOF_ORDER_ID = "ORD-999999"


@dataclass(frozen=True)
class Refusal:
    label: str
    refused: bool
    rules: list[str]


def valid_order(now: datetime) -> dict:
    """A well-formed order, the base every bad example breaks in one or two places."""
    return {
        "_id": PROOF_ORDER_ID,
        "tenantId": "myonlineretail",
        "customerId": "CUS-0020",
        "region": "LATAM",
        "status": "placed",
        "placedAt": now,
        "items": [{"productId": "PRD-0001", "sku": "PRD-0001-RED-M", "qty": 1, "unitPrice": 99.9}],
        "totals": {"total": 99.9, "currency": "BRL"},
        "statusHistory": [{"status": "placed", "at": now}],
    }


def bad_orders(now: datetime) -> list[tuple[str, dict]]:
    no_customer = {key: value for key, value in valid_order(now).items() if key != "customerId"}
    item = {**valid_order(now)["items"][0], "qty": 0}
    return [
        ("no customer and an unknown status", {**no_customer, "status": "flying"}),
        ("an item with zero units", {**valid_order(now), "items": [item]}),
        ("no items, total as text", {**valid_order(now), "items": [], "totals": {"total": "99,90", "currency": "BRL"}}),
    ]


def schema_refusals(database: Database, now: datetime | None = None) -> list[Refusal]:
    """Try each bad order; refused=False means the validator is off (and the insert was rolled back)."""
    now = now or datetime.now(UTC)
    return [Refusal(label, *_try_insert(database, order)) for label, order in bad_orders(now)]


def _try_insert(database: Database, order: dict) -> tuple[bool, list[str]]:
    def insert(session: ClientSession) -> None:
        database[db.ORDERS].insert_one(order, session=session)

    try:
        _always_abort(database, insert)
    except WriteError as error:
        if error.code != DOCUMENT_FAILED_VALIDATION:
            raise
        return True, rule_failures((error.details or {}).get("errInfo", {}))
    return False, []


def _always_abort(database: Database, work: Callable[[ClientSession], None]) -> None:
    with database.client.start_session() as session:
        session.start_transaction()
        try:
            work(session)
        finally:
            session.abort_transaction()


@dataclass(frozen=True)
class RollbackProof:
    first: Offer
    second: Offer
    asked_of_second: int
    before: int  # units of the first line before the purchase
    inside: int | None  # inside the transaction, after taking the first line (None: never got there)
    after: int  # after the abort
    committed: bool


def rollback_proof(database: Database, region: str) -> RollbackProof:
    """Buy two lines; the second asks one unit more than there is, so the transaction aborts."""
    cart = CartCheckout(Checkout(database))
    lines = in_stock_lines(cart, region)
    offers = [cart.offer_for(region, line) for line in lines]
    asked = offers[1].available + 1
    lines[1] = CartLine(lines[1].product_id, lines[1].color, lines[1].size, asked)
    shopper = Shopper("myonlineretail", PROOF_SESSION, "CUS-0020", region, "en")
    before = units(database, offers[0])
    seen_inside: list[int] = []

    def take_both(session: ClientSession):
        try:
            return cart.take_and_order(session, shopper, lines, offers)
        except SoldOutDuringCheckout:
            seen_inside.append(units(database, offers[0], session))
            raise

    committed = True
    with database.client.start_session() as session:
        try:
            session.with_transaction(take_both)
        except SoldOutDuringCheckout:
            committed = False
    return RollbackProof(
        offers[0],
        offers[1],
        asked,
        before,
        seen_inside[0] if seen_inside else None,
        units(database, offers[0]),
        committed,
    )


def in_stock_lines(cart: CartCheckout, region: str) -> list[CartLine]:
    """The first two products with units in the region (one unit each), in a stable order."""
    lines: list[CartLine] = []
    for row in cart.database[db.INVENTORY].find({"region": region}).sort("_id", 1):
        if available(row) < 1 or any(line.product_id == row["productId"] for line in lines):
            continue
        product = cart.database[db.PRODUCTS].find_one({"_id": row["productId"]})
        variant = next(v for v in product["variants"] if v["sku"] == row["sku"])
        line = CartLine(product["_id"], variant["color"], variant["size"])
        offer = cart.offer_for(region, line)
        if offer is not None and offer.available >= 1:
            lines.append(line)
        if len(lines) == 2:
            return lines
    raise RuntimeError(f"fewer than two products with units in {region}")


def units(database: Database, offer: Offer, session: ClientSession | None = None) -> int:
    return available(database[db.INVENTORY].find_one({"_id": offer.stock_id}, session=session))
