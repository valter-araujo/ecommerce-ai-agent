"""The `location` field (ISO country of the customer) on customers and orders already in Atlas.

`location` is the first field of the proposed shard key {location, customerId} (README, sharding); the
cluster stays a replica set. It is the customer's country, not where the purchase happened.
Only this field is written: `$set` where it is missing, `$unset` to undo. Idempotent.
Run: python -m scripts.location_field status | backfill | undo   (as seed_admin)
"""

import sys

from pymongo.database import Database

from copilot import db
from copilot.config import get_settings

MISSING = {"location": {"$exists": False}}
COLLECTIONS = (db.CUSTOMERS, db.ORDERS)


def counts(database: Database) -> dict[str, tuple[int, int]]:
    """(with location, total) per collection."""
    return {
        name: (database[name].count_documents({"location": {"$exists": True}}), database[name].count_documents({}))
        for name in COLLECTIONS
    }


def backfill(database: Database) -> dict[str, int]:
    """customers: location = country. orders: location = the country of the order's customer."""
    customers = database[db.CUSTOMERS].update_many(
        {**MISSING, "country": {"$type": "string"}}, [{"$set": {"location": "$country"}}]
    )
    countries = {
        row["_id"]: row["country"] for row in database[db.CUSTOMERS].find({}, {"country": 1}) if row.get("country")
    }
    orders = 0
    for customer_id, country in countries.items():
        orders += (
            database[db.ORDERS]
            .update_many({**MISSING, "customerId": customer_id}, {"$set": {"location": country}})
            .modified_count
        )
    return {db.CUSTOMERS: customers.modified_count, db.ORDERS: orders}


def undo(database: Database) -> dict[str, int]:
    return {
        name: database[name].update_many({"location": {"$exists": True}}, {"$unset": {"location": ""}}).modified_count
        for name in COLLECTIONS
    }


def report(title: str, rows: dict) -> None:
    print(title)
    for name, value in rows.items():
        print(f"  {name:<10} {value}")


def main() -> None:
    action = sys.argv[1] if len(sys.argv) > 1 else "status"
    if action not in {"status", "backfill", "undo"}:
        raise SystemExit("usage: python -m scripts.location_field status | backfill | undo")
    settings = get_settings()
    database = db.connect(settings, settings.admin_user)[settings.mongodb_db]
    report("before (with location, total)", counts(database))
    if action == "backfill":
        report("written", backfill(database))
    elif action == "undo":
        report("removed", undo(database))
    if action != "status":
        report("after (with location, total)", counts(database))


if __name__ == "__main__":
    main()
