"""The shopper's «My orders» screen: their orders, newest first, with the shipment and each item's product.

Read-only, as retail_ro. One aggregation on orders: the session's customer only (never a value from the
screen), then $lookup into shipments (tracking) and products (name in the shopper's language, picture).
Index: orders {customerId: 1, placedAt: -1}; shipments {orderId: 1}; products by _id.
"""

from dataclasses import asdict, dataclass

from pymongo.database import Database

from copilot import db
from copilot.store import TEXT_LOCALE

MAX_ORDERS = 20  # a demo customer has a handful; the screen pages by period, not by scrolling forever


@dataclass(frozen=True)
class OrderItem:
    product_id: str
    name: str
    image: str
    color: str
    size: str
    qty: int


@dataclass(frozen=True)
class Shipment:
    carrier: str
    tracking: str
    status: str
    eta: str | None
    delivered_at: str | None


@dataclass(frozen=True)
class Order:
    id: str
    placed_at: str
    status: str
    total: float
    currency: str
    items: list[OrderItem]
    shipment: Shipment | None
    history: list[dict]


def my_orders_pipeline(tenant_id: str, customer_id: str) -> list[dict]:
    """The aggregation the screen runs, as the Atlas I/O strip shows it."""
    return [
        {"$match": {"tenantId": tenant_id, "customerId": customer_id}},
        {"$sort": {"placedAt": -1}},
        {"$limit": MAX_ORDERS},
        {
            "$lookup": {
                "from": db.SHIPMENTS,
                "localField": "_id",
                "foreignField": "orderId",
                "as": "shipment",
                "pipeline": [
                    {"$project": {"_id": 0, "carrier": 1, "trackingNumber": 1, "status": 1, "eta": 1, "deliveredAt": 1}}
                ],
            }
        },
        {
            "$lookup": {
                "from": db.PRODUCTS,
                "localField": "items.productId",
                "foreignField": "_id",
                "as": "products",
                "pipeline": [{"$project": {"name": 1, "locales": 1, "image": 1}}],
            }
        },
        {
            "$project": {
                "status": 1,
                "placedAt": 1,
                "items": 1,
                "totals": 1,
                "statusHistory": 1,
                "shipment": 1,
                "products": 1,
            }
        },
    ]


def find_my_orders(database: Database, tenant_id: str, customer_id: str, locale: str) -> list[Order]:
    rows = database[db.ORDERS].aggregate(my_orders_pipeline(tenant_id, customer_id))
    return [order_from(row, locale) for row in rows]


def order_from(row: dict, locale: str) -> Order:
    products = {product["_id"]: product for product in row.get("products", [])}
    shipment = (row.get("shipment") or [None])[0]
    return Order(
        id=row["_id"],
        placed_at=iso(row["placedAt"]),
        status=row["status"],
        total=row["totals"]["total"],
        currency=row["totals"]["currency"],
        items=[item_from(item, products.get(item["productId"], {}), locale) for item in row.get("items", [])],
        shipment=shipment_from(shipment) if shipment else None,
        history=[{"status": step["status"], "at": iso(step["at"])} for step in row.get("statusHistory", [])],
    )


def item_from(item: dict, product: dict, locale: str) -> OrderItem:
    text_locale = TEXT_LOCALE.get(locale)
    localized = product.get("locales", {}).get(text_locale, {}) if text_locale else {}
    return OrderItem(
        product_id=item["productId"],
        name=localized.get("name", product.get("name", item["name"])),
        image=product.get("image", ""),
        color=item["color"],
        size=item["size"],
        qty=item["qty"],
    )


def shipment_from(doc: dict) -> Shipment:
    return Shipment(
        carrier=doc["carrier"],
        tracking=doc["trackingNumber"],
        status=doc["status"],
        eta=iso(doc.get("eta")),
        delivered_at=iso(doc.get("deliveredAt")),
    )


def iso(value) -> str | None:
    return value.isoformat() if value is not None else None


def as_json(orders: list[Order]) -> list[dict]:
    return [asdict(order) for order in orders]
