"""What a shopper tells the store about a product: «Avise-me quando chegar» and «Relatar um problema».

Two separate features, two collections, both written by checkout_app (see copilot/access.py):

- restock_requests: one document per shopper and sold-out variant in their region. Asking again
  replaces it (same _id), cancelling deletes it. When the stock of that variant comes back, the
  projector's live feed counts who is waiting (copilot/live.py). No message is really sent: the
  demo shows where the notice would go (Mira or WhatsApp).
- product_reports: append-only. A reason from a fixed list and the shopper's text, which the
  screen asks to keep free of personal data. Problems with an order go to Mira, not here.

Everything the audience writes is marked source="live-demo", so the Reset demo removes it.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import StrEnum

from pymongo.database import Database

from copilot import db
from copilot.checkout import Shopper

MAX_REPORT_CHARS = 500
WHATSAPP_DIGITS = (10, 15)  # E.164 without the plus: country code and number


class NoticeChannel(StrEnum):
    MIRA = "mira"
    WHATSAPP = "whatsapp"


class ReportReason(StrEnum):
    """The screen's list, without «problem with my order»: that one opens Mira instead of a form."""

    MISSING_INFO = "missing_info"
    PHOTOS_MISMATCH = "photos_mismatch"
    PRICE = "price"
    OFFENSIVE = "offensive"
    UNSAFE = "unsafe"
    OTHER = "other"


class UnknownVariant(ValueError):
    """The product has no variant of that color and size."""


@dataclass(frozen=True)
class Variant:
    product_id: str
    name: str
    sku: str
    color: str
    size: str


@dataclass(frozen=True)
class RestockRequest:
    variant: Variant
    channel: NoticeChannel
    whatsapp: str | None = None  # digits only; required for the WhatsApp channel


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def only_digits(phone: str) -> str:
    return "".join(char for char in phone if char.isdigit())


def valid_whatsapp(phone: str | None) -> str:
    digits = only_digits(phone or "")
    low, high = WHATSAPP_DIGITS
    if not low <= len(digits) <= high:
        raise ValueError(f"WhatsApp number needs {low} to {high} digits")
    return digits


def restock_id(shopper: Shopper, sku: str) -> str:
    """One request per customer, variant and region: asking twice keeps one document."""
    return f"{shopper.tenant}:{shopper.customer_id}:{sku}:{shopper.region}"


def restock_document(shopper: Shopper, request: RestockRequest, at: datetime) -> dict:
    variant = request.variant
    return {
        "_id": restock_id(shopper, variant.sku),
        "tenantId": shopper.tenant,
        "customerId": shopper.customer_id,
        "region": shopper.region,
        "productId": variant.product_id,
        "name": variant.name,
        "sku": variant.sku,
        "color": variant.color,
        "size": variant.size,
        "channel": request.channel.value,
        "whatsapp": request.whatsapp if request.channel is NoticeChannel.WHATSAPP else None,
        "locale": shopper.locale,
        "status": "waiting",
        "createdAt": at,
        "source": db.LIVE_DEMO,
    }


def report_document(shopper: Shopper, product: dict, reason: ReportReason, text: str, at: datetime) -> dict:
    """The shopper's report. The session and the fictional customer identify it; no name or e-mail."""
    return {
        "tenantId": shopper.tenant,
        "productId": product["_id"],
        "name": product["name"],
        "region": shopper.region,
        "reason": reason.value,
        "text": text.strip()[:MAX_REPORT_CHARS],
        "customerId": shopper.customer_id,
        "sessionId": shopper.session_id,
        "locale": shopper.locale,
        "at": at,
        "source": db.LIVE_DEMO,
    }


def variant_of(product: dict, color: str, size: str) -> Variant:
    for variant in product.get("variants", []):
        if (variant["color"], variant["size"]) == (color, size):
            return Variant(product["_id"], product["name"], variant["sku"], color, size)
    raise UnknownVariant(f"{product['_id']} has no {color}/{size}")


def request_view(document: dict | None) -> dict | None:
    """What the product page shows: the waiting request of this variant, if any."""
    if document is None:
        return None
    return {key: document[key] for key in ("sku", "color", "size", "channel", "region")}


class StoreFeedback:
    """Restock requests and product reports, against the database of the checkout_app user."""

    def __init__(self, database: Database, clock: Callable[[], datetime] = utc_now):
        self.database = database
        self.clock = clock

    def product(self, product_id: str) -> dict | None:
        return self.database[db.PRODUCTS].find_one({"_id": product_id}, {"name": 1, "variants": 1})

    def variant(self, product_id: str, color: str, size: str) -> Variant:
        product = self.product(product_id)
        if product is None:
            raise UnknownVariant(f"no product {product_id}")
        return variant_of(product, color, size)

    def ask_restock(self, shopper: Shopper, request: RestockRequest) -> dict:
        document = restock_document(shopper, request, self.clock())
        self.database[db.RESTOCK_REQUESTS].replace_one({"_id": document["_id"]}, document, upsert=True)
        return document

    def cancel_restock(self, shopper: Shopper, sku: str) -> bool:
        return self.database[db.RESTOCK_REQUESTS].delete_one({"_id": restock_id(shopper, sku)}).deleted_count == 1

    def waiting(self, shopper: Shopper, product_id: str) -> list[dict]:
        """The shopper's requests for this product in their region, one per variant."""
        query = {"tenantId": shopper.tenant, "customerId": shopper.customer_id, "region": shopper.region}
        return list(self.database[db.RESTOCK_REQUESTS].find({**query, "productId": product_id}))

    def report(self, shopper: Shopper, product_id: str, reason: ReportReason, text: str) -> dict:
        product = self.product(product_id)
        if product is None:
            raise UnknownVariant(f"no product {product_id}")
        document = report_document(shopper, product, reason, text, self.clock())
        self.database[db.PRODUCT_REPORTS].insert_one(document)
        return document
