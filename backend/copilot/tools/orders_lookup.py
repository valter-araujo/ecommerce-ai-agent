"""Read-only order lookup. Runs with the retail_ro user, which cannot write.

The filter is built here, never by the LLM: the customer comes from the
session, so one customer can never read another customer's orders.
"""

import re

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
# «my last order», «meu último pedido», «mi último pedido»: only the newest one, so the model cannot pick another.
LATEST_ORDER = re.compile(r"\b(last|latest|most recent|últim[oa]s?|mais recente|más reciente)\b", re.I)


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
    limit = orders_limit(query, text)
    orders = database[db.ORDERS].find(query, PROJECTION).sort(list(NEWEST_FIRST.items())).limit(limit)
    return list(orders), query


def orders_limit(query: dict, text: str) -> int:
    """One order when the customer asks for the latest one by words, not by id; else up to MAX_ORDERS."""
    return 1 if "_id" not in query and LATEST_ORDER.search(text) else MAX_ORDERS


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
