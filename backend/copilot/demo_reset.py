"""Put the store back as the demo script expects: the Reset demo button and make stock-reset.

Removes only what the audience bought live (source="live-demo"): those orders, their
shipments (the order-status Triggers create them, marked live-demo too) and their
checkout_events, and what they told the store (restock requests, product reports).
Then the stock rows go back to the seed, and the rehearsal order
ORD-199001 comes back at "placed", so the Atlas Triggers walk it to "delivered" again
(about 10 s per step). Synthetic history and every seeded order stay.
The API runs it as demo_reset, the scripts as seed_admin (see copilot/access.py).
"""

from dataclasses import asdict, dataclass
from datetime import UTC, datetime

from pymongo.database import Database

from copilot import db
from copilot.seed_data import days_to_today, key_filter, load_seed_documents, shifted_document, upsert_all

LIVE = {"source": db.LIVE_DEMO}
DEMO_ORDER_ID = "ORD-199001"  # above the seeded ORD-100xxx, below the live purchases' ORD-2xxxxx
TEMPLATE_ORDER_ID = "ORD-100002"  # Ari's seeded order (same customer, region and items)


@dataclass(frozen=True)
class ResetResult:
    purchases_removed: int  # live orders bought by the audience (the rehearsal order not counted)
    shipments_removed: int
    events_removed: int
    feedback_removed: int  # restock requests, product reports and favorites of the audience
    stock_rows_restored: int
    demo_order_id: str

    def view(self) -> dict:
        return asdict(self)


def shipment_id(order_id: str) -> str:
    return f"SHP-{order_id.split('-')[1]}"


def live_purchase_count(database: Database) -> int:
    """What the confirmation dialog announces: orders the audience bought live."""
    return database[db.ORDERS].count_documents({**LIVE, "_id": {"$ne": DEMO_ORDER_ID}})


def demo_order(template: dict, now: datetime) -> dict:
    """The template's customer and items, as a fresh order that the Triggers will move."""
    order = {key: template[key] for key in ("tenantId", "customerId", "region", "items", "totals")}
    if "location" in template:  # the proposed shard key's first field travels with the order
        order["location"] = template["location"]
    return order | {
        "_id": DEMO_ORDER_ID,
        "status": "placed",
        "placedAt": now,
        "updatedAt": now,
        "statusHistory": [{"status": "placed", "at": now}],
        "source": db.LIVE_DEMO,
    }


def reset_demo_order(database: Database, now: datetime) -> dict:
    """ORD-199001 back at "placed", without its shipment."""
    template = database[db.ORDERS].find_one({"_id": TEMPLATE_ORDER_ID})
    if template is None:
        raise RuntimeError(f"{TEMPLATE_ORDER_ID} not found: run make seed first")
    order = demo_order(template, now)
    database[db.ORDERS].replace_one(key_filter(order), order, upsert=True)
    database[db.SHIPMENTS].delete_many({"_id": shipment_id(DEMO_ORDER_ID), **LIVE})
    return order


def reset_demo(database: Database, now: datetime | None = None) -> ResetResult:
    purchases = live_purchase_count(database)
    live_orders = [order["_id"] for order in database[db.ORDERS].find(LIVE, {"_id": 1})]
    shipments = database[db.SHIPMENTS].delete_many({"$or": [{"orderId": {"$in": live_orders}}, LIVE]})
    database[db.ORDERS].delete_many(LIVE)
    events = database[db.CHECKOUT_EVENTS].delete_many(LIVE)
    feedback = sum(database[name].delete_many(LIVE).deleted_count for name in db.SHOPPER_WRITES)
    now = now or datetime.now(UTC)
    stock = [shifted_document(row, days_to_today(now)) for row in load_seed_documents(db.INVENTORY)]
    _, restored, _ = upsert_all(database[db.INVENTORY], stock)
    order = reset_demo_order(database, now)
    return ResetResult(purchases, shipments.deleted_count, events.deleted_count, feedback, restored, order["_id"])
