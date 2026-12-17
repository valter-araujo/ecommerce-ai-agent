"""Read-only order lookup. Runs with the retail_ro user, which cannot write.

The filter is built here, never by the LLM: the customer comes from the
session, so one customer can never read another customer's orders.
"""

from pymongo.database import Database

from copilot import db
from copilot.tools.guardrails import ORDER_ID

MAX_ORDERS = 5
PROJECTION = {
    "_id": 1,
    "status": 1,
    "placedAt": 1,
    "items.name": 1,
    "items.qty": 1,
    "totals.total": 1,
    "totals.currency": 1,
}


def find_orders(database: Database, customer: dict, text: str) -> tuple[list[dict], dict]:
    """The customer's orders (the ones named in the text, if any), newest first, and the filter used."""
    query = {"tenantId": customer["tenantId"], "customerId": customer["_id"]}
    order_ids = sorted({m.upper() for m in ORDER_ID.findall(text)})
    if order_ids:
        query["_id"] = {"$in": order_ids}
    return list(database[db.ORDERS].find(query, PROJECTION).sort("placedAt", -1).limit(MAX_ORDERS)), query


def attach_shipments(database: Database, orders: list[dict]) -> list[str]:
    """Adds each order's shipment (or None); returns the ids of the orders that have one."""
    shipments = {
        s["orderId"]: s
        for s in database[db.SHIPMENTS].find(
            {"orderId": {"$in": [o["_id"] for o in orders]}},
            {"_id": 0, "orderId": 1, "carrier": 1, "status": 1, "eta": 1, "trackingNumber": 1},
        )
    }
    for order in orders:
        order["shipment"] = shipments.get(order["_id"])
    return sorted(shipments)
