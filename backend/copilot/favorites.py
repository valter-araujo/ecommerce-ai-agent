"""«Favoritos»: the heart on a product, kept in the favorites collection.

One document per customer and product, written by checkout_app (see copilot/access.py): saving
twice keeps one document (insert only, the duplicate _id is ignored), removing deletes it. The
document keeps the product's name and drawing, so «Minha conta» lists favorites without reading
products. Everything the audience saves is marked source="live-demo", so the Reset demo removes it.
"""

from collections.abc import Callable
from datetime import datetime

from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from copilot import db
from copilot.checkout import Shopper
from copilot.store import TEXT_LOCALE
from copilot.store_feedback import utc_now

MAX_FAVORITES = 60  # what «Minha conta» lists; a demo shopper saves a handful


class UnknownProduct(LookupError):
    """No product with that id."""


def favorite_id(shopper: Shopper, product_id: str) -> str:
    return f"{shopper.tenant}:{shopper.customer_id}:{product_id}"


def favorite_document(shopper: Shopper, product: dict, at: datetime) -> dict:
    colors = [variant["color"] for variant in product.get("variants", [])]
    return {
        "_id": favorite_id(shopper, product["_id"]),
        "tenantId": shopper.tenant,
        "customerId": shopper.customer_id,
        "productId": product["_id"],
        "name": product["name"],
        "names": localized_names(product),
        "image": product.get("image", ""),
        "color": colors[0] if colors else None,
        "savedAt": at,
        "source": db.LIVE_DEMO,
    }


def localized_names(product: dict) -> dict[str, str]:
    """The product's name in each text locale, so «Minha conta» lists it in the shopper's language."""
    names = {text_locale: text["name"] for text_locale, text in product.get("locales", {}).items() if text.get("name")}
    return {"en": product["name"], **names}


def favorite_view(document: dict, locale: str = "en") -> dict:
    """What the screen gets, in the screen's language: no tenant or customer ids."""
    names = document.get("names", {})
    return {
        "product_id": document["productId"],
        "name": names.get(TEXT_LOCALE.get(locale, "en")) or document["name"],
        "image": document.get("image", ""),
        "color": document.get("color"),
        "saved_at": document["savedAt"].isoformat(),
    }


class Favorites:
    """The shopper's favorites, against the database of the checkout_app user."""

    def __init__(self, database: Database, clock: Callable[[], datetime] = utc_now):
        self.collection = database[db.FAVORITES]
        self.products = database[db.PRODUCTS]
        self.clock = clock

    def save(self, shopper: Shopper, product_id: str) -> dict:
        product = self.products.find_one(
            {"_id": product_id}, {"name": 1, "locales": 1, "image": 1, "variants.color": 1}
        )
        if product is None:
            raise UnknownProduct(product_id)
        document = favorite_document(shopper, product, self.clock())
        try:
            self.collection.insert_one(document)
        except DuplicateKeyError:
            pass  # already a favorite: the first save stays
        return document

    def remove(self, shopper: Shopper, product_id: str) -> bool:
        return self.collection.delete_one({"_id": favorite_id(shopper, product_id)}).deleted_count == 1

    def listed(self, shopper: Shopper) -> list[dict]:
        """Newest first, served by the index {customerId, savedAt}."""
        query = {"tenantId": shopper.tenant, "customerId": shopper.customer_id}
        return list(self.collection.find(query).sort("savedAt", -1).limit(MAX_FAVORITES))
