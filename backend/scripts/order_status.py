"""Shows one order's status history, read-only (retail_ro): proof that the Atlas Triggers moved it.

Run: python -m scripts.order_status [ORDER_ID] [--watch SECONDS]
Default order: the rehearsal order that make stock-reset puts back at placed. With --watch it re-reads every 5 s.
"""

import argparse
import time

from pymongo.database import Database

from copilot import db
from copilot.config import get_settings
from copilot.demo_reset import DEMO_ORDER_ID, shipment_id

POLL_SECONDS = 5


def status_lines(database: Database, order_id: str) -> list[str]:
    order = database[db.ORDERS].find_one({"_id": order_id}, {"status": 1, "statusHistory": 1})
    if order is None:
        return [f"{order_id}: not found"]
    lines = [f"{order_id}: {order['status']}"]
    for step in order.get("statusHistory", []):
        lines.append(f"  {step['at']:%H:%M:%S} UTC  {step['status']:<11} {step.get('by', '')}")
    shipment = database[db.SHIPMENTS].find_one({"_id": shipment_id(order_id)}, {"status": 1, "carrier": 1})
    if shipment:
        lines.append(f"  shipment {shipment['_id']}: {shipment['status']} ({shipment['carrier']})")
    return lines


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("order_id", nargs="?", default=DEMO_ORDER_ID)
    parser.add_argument("--watch", type=int, default=0, help="keep reading for this many seconds")
    args = parser.parse_args()
    settings = get_settings()
    database = db.connect(settings, settings.retail_user)[settings.mongodb_db]
    deadline = time.monotonic() + args.watch
    while True:
        print("\n".join(status_lines(database, args.order_id)), flush=True)
        if time.monotonic() >= deadline:
            return
        time.sleep(POLL_SECONDS)
        print()


if __name__ == "__main__":
    main()
