"""Change events as the projector sees them (no Atlas)."""

from datetime import datetime, timezone

from copilot.live import Kind, LiveFeed, order_event, stock_event

PLACED = datetime(2026, 12, 23, 17, 0, tzinfo=timezone.utc)


def order(status="placed", history=("placed",), by=None):
    steps = [{"status": s, "at": PLACED} for s in history]
    if by:
        steps[-1]["by"] = by
    return {
        "_id": "ORD-512345",
        "customerId": "CUS-0020",
        "region": "LATAM",
        "status": status,
        "items": [{"name": "Alder Wool Coat", "color": "navy", "size": "M"}],
        "totals": {"total": 233.41, "currency": "BRL"},
        "statusHistory": steps,
        "source": "live-demo",
    }


def test_an_insert_is_a_new_order():
    event = order_event({"operationType": "insert", "fullDocument": order()})
    assert event["kind"] == Kind.ORDER_PLACED and event["product"] == "Alder Wool Coat" and event["currency"] == "BRL"


def test_a_status_update_says_from_where_and_who_moved_it():
    moved = order("processing", ("placed", "processing"), by="atlas-trigger")
    event = order_event({"operationType": "update", "fullDocument": moved})
    assert (event["kind"], event["previous_status"], event["status"], event["by"]) == (
        Kind.ORDER_STATUS,
        "placed",
        "processing",
        "atlas-trigger",
    )


def test_a_deleted_order_is_skipped():
    assert order_event({"operationType": "update", "fullDocument": None}) is None


def test_stock_counts_available_units_and_flags_low_stock():
    row = {"_id": "S@W", "sku": "S", "warehouse": "W", "region": "LATAM", "onHand": 3, "reserved": 2}
    event = stock_event({"operationType": "update", "fullDocument": row}, before=2)
    assert (event["available"], event["before"], event["low_stock"]) == (1, 2, True)


class Collection:
    def find(self, query):
        return [{"_id": i, "onHand": 2, "reserved": 0} for i in query["_id"]["$in"]]


def feed() -> LiveFeed:
    return LiveFeed({"inventory": Collection()}, clock=lambda: PLACED.replace(second=1))


def test_the_feed_remembers_units_and_times_each_change():
    live = feed()
    live.remember_offer_stock()
    seen = []
    live.subscribe(seen.append)
    row = {"_id": "PRD-0001-NVY-M@WH-LATAM-SAO", "sku": "s", "warehouse": "w", "region": "LATAM"}
    change = {"operationType": "update", "fullDocument": {**row, "onHand": 1, "reserved": 0}, "wallTime": PLACED}
    live.publish(live.translate_stock(change), change)
    assert (seen[0]["before"], seen[0]["available"], seen[0]["atlas_to_api_ms"]) == (2, 1, 1000)


def test_a_late_projector_gets_the_latest_events_first():
    live = feed()
    live.publish({"kind": Kind.ORDER_PLACED}, {})
    assert live.subscribe(lambda event: None)[0]["kind"] == Kind.ORDER_PLACED
