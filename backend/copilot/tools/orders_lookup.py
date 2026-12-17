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
    "updatedAt": 1,  # live-demo orders: when the order-status Trigger last moved it
    "statusHistory": {"$slice": -1},  # only the latest step: who moved it and when
}

SHIPMENT_PROJECTION = {"_id": 0, "orderId": 1, "carrier": 1, "status": 1, "eta": 1, "trackingNumber": 1}
NEWEST_FIRST = {"placedAt": -1}


def orders_filter(customer: dict, text: str) -> dict:
    """The session's customer, plus the order ids named in the text, if any."""
    query = {"tenantId": customer["tenantId"], "customerId": customer["_id"]}
    order_ids = sorted({m.upper() for m in ORDER_ID.findall(text)})
    if order_ids:
        query["_id"] = {"$in": order_ids}
    return query


def find_orders(database: Database, customer: dict, text: str) -> tuple[list[dict], dict]:
    """The customer's orders (the ones named in the text, if any), newest first, and the filter used."""
    query = orders_filter(customer, text)
    orders = database[db.ORDERS].find(query, PROJECTION).sort(list(NEWEST_FIRST.items())).limit(MAX_ORDERS)
    return list(orders), query


def shipments_filter(order_ids: list[str]) -> dict:
    return {"orderId": {"$in": order_ids}}


def attach_shipments(database: Database, orders: list[dict]) -> list[str]:
    """Adds each order's shipment (or None); returns the ids of the orders that have one."""
    shipments = {
        s["orderId"]: s
        for s in database[db.SHIPMENTS].find(shipments_filter([o["_id"] for o in orders]), SHIPMENT_PROJECTION)
    }
    for order in orders:
        order["shipment"] = shipments.get(order["_id"])
    return sorted(shipments)
