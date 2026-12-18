"""The pitch moment of «Avise-me»: a sold-out product arrives in one warehouse, live.

Puts units of every variant of the product back in the warehouse that ships the region
(the one the store shows), as an update the inventory change stream sees. The operations
panel then shows who was waiting for it. make stock-reset makes it sold out again.
Run: python -m scripts.restock PRD-0004 EU [units]   (as seed_admin)
"""

import sys

from copilot import db
from copilot.checkout import OFFER_WAREHOUSE
from copilot.config import get_settings

DEFAULT_UNITS = 5


def restock(database, product_id: str, region: str, units: int) -> int:
    """onHand = reserved + units in the region's warehouse; returns the stock rows changed."""
    warehouse = OFFER_WAREHOUSE[region]
    rows = database[db.INVENTORY].update_many(
        {"productId": product_id, "warehouse": warehouse},
        [{"$set": {"onHand": {"$add": ["$reserved", units]}}}],
    )
    return rows.modified_count


def main() -> None:
    if len(sys.argv) < 3 or sys.argv[2] not in OFFER_WAREHOUSE:
        sys.exit(f"usage: python -m scripts.restock PRODUCT_ID {{{','.join(OFFER_WAREHOUSE)}}} [units]")
    product_id, region = sys.argv[1], sys.argv[2]
    units = int(sys.argv[3]) if len(sys.argv) > 3 else DEFAULT_UNITS
    settings = get_settings()
    with db.connect(settings, settings.admin_user) as client:
        changed = restock(client[settings.mongodb_db], product_id, region, units)
    print(f"{product_id} in {OFFER_WAREHOUSE[region]}: {changed} stock rows now with {units} units each")


if __name__ == "__main__":
    main()
