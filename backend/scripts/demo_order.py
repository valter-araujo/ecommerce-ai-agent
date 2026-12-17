"""One live-demo order for Ari, back at "placed": the order-status Trigger moves it from there.

Fallback for the stage when the live purchase is not at hand, and a quick way to rehearse
the Trigger: each run puts ORD-199001 back at "placed" (now, in UTC) and removes its
shipment, so the next minutes show placed -> processing -> shipped -> delivered again.
The items are copied from Ari's seeded order ORD-100002. Writes only these two documents.
Run: python -m scripts.demo_order   (as seed_admin)
"""

from datetime import UTC, datetime

from pymongo.database import Database

from copilot import db
from copilot.config import get_settings
from scripts.seed import key_filter

DEMO_ORDER_ID = "ORD-199001"  # above the seeded ORD-100xxx, below the live purchases' ORD-2xxxxx
TEMPLATE_ORDER_ID = "ORD-100002"  # Ari's seeded order (same customer, region and items)


def shipment_id(order_id: str) -> str:
    return f"SHP-{order_id.split('-')[1]}"


def demo_order(template: dict, now: datetime) -> dict:
    """The template's customer and items, as a fresh order that the Trigger will move."""
    order = {key: template[key] for key in ("tenantId", "customerId", "region", "items", "totals")}
    return order | {
        "_id": DEMO_ORDER_ID,
        "status": "placed",
        "placedAt": now,
        "updatedAt": now,
        "statusHistory": [{"status": "placed", "at": now}],
        "source": db.LIVE_DEMO,
    }


def reset_demo_order(database: Database, now: datetime) -> dict:
    template = database[db.ORDERS].find_one({"_id": TEMPLATE_ORDER_ID})
    if template is None:
        raise RuntimeError(f"{TEMPLATE_ORDER_ID} not found: run make seed first")
    order = demo_order(template, now)
    database[db.ORDERS].replace_one(key_filter(order), order, upsert=True)
    database[db.SHIPMENTS].delete_one({"_id": shipment_id(DEMO_ORDER_ID), "source": db.LIVE_DEMO})
    return order


def main() -> None:
    settings = get_settings()
    database = db.connect(settings, settings.admin_user)[settings.mongodb_db]
    order = reset_demo_order(database, datetime.now(UTC))
    print(f"{order['_id']} is 'placed' at {order['placedAt']:%H:%M:%S} UTC (source={db.LIVE_DEMO}).")
    print("With the Atlas Trigger on, it moves one step per minute: ask the agent 'Where is my order ORD-199001?'")


if __name__ == "__main__":
    main()
