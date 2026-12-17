"""Put the store back as the demo script expects, before a rehearsal or the demo (DIF-10).

Removes only what the audience bought live (source="live-demo"): those orders, their
shipments (the order-status Trigger creates them, marked live-demo too) and their checkout_events. Then the
stock rows go back to the seed, and the rehearsal order ORD-199001 comes back at "placed"
(scripts/demo_order.py), so the Atlas Triggers walk it to "delivered" again in about 30 s.
Synthetic history and every seeded order stay.
Run: python -m scripts.stock_reset   (as seed_admin)
"""

from datetime import UTC, datetime

from copilot import db
from copilot.checkout import LIVE_DEMO
from copilot.config import get_settings
from scripts.demo_order import reset_demo_order
from scripts.seed import load_seed_documents, upsert_all

LIVE = {"source": LIVE_DEMO}


def reset(database, now: datetime | None = None) -> dict[str, int]:
    live_orders = [order["_id"] for order in database[db.ORDERS].find(LIVE, {"_id": 1})]
    removed = {
        db.SHIPMENTS: database[db.SHIPMENTS]
        .delete_many({"$or": [{"orderId": {"$in": live_orders}}, LIVE]})
        .deleted_count,
        db.ORDERS: database[db.ORDERS].delete_many(LIVE).deleted_count,
        db.CHECKOUT_EVENTS: database[db.CHECKOUT_EVENTS].delete_many(LIVE).deleted_count,
    }
    _, restored, _ = upsert_all(database[db.INVENTORY], load_seed_documents(db.INVENTORY))
    demo_order = reset_demo_order(database, now or datetime.now(UTC))
    return {**removed, f"{db.INVENTORY} restored": restored, f"{demo_order['_id']} placed": 1}


def main() -> None:
    settings = get_settings()
    with db.connect(settings, settings.admin_user) as client:
        for name, count in reset(client[settings.mongodb_db]).items():
            print(f"{name:<22} {count:>6}")


if __name__ == "__main__":
    main()
