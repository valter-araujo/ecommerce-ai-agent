"""Change events as the projector sees them (no Atlas)."""

from datetime import datetime, timezone

from pymongo.errors import AutoReconnect

from copilot.live import (
    REOPEN_FIRST_SECONDS,
    REOPEN_MAX_SECONDS,
    Kind,
    LiveFeed,
    next_wait,
    order_event,
    report_event,
    stock_event,
)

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


def test_reopening_waits_longer_each_time_up_to_a_minute():
    waits = [REOPEN_FIRST_SECONDS]
    for _ in range(8):
        waits.append(next_wait(waits[-1]))
    assert waits[:4] == [2, 4, 8, 16] and waits[-1] == REOPEN_MAX_SECONDS


class FailingCollection:
    def __init__(self, feed):
        self.feed = feed
        self.opened = 0

    def watch(self, *args, **kwargs):
        self.opened += 1
        if self.opened == 3:
            self.feed.stopping.set()
        raise AutoReconnect("down")


def test_a_failing_stream_backs_off_instead_of_spinning(monkeypatch):
    live = LiveFeed({})
    waits = []
    monkeypatch.setattr(live.stopping, "wait", lambda seconds: waits.append(seconds))
    collection = FailingCollection(live)
    live.database = {"orders": collection}
    live.follow("orders", [], order_event)
    assert waits == [2, 4, 8] and live.connected["orders"] is False


def test_a_cart_order_says_how_many_products_it_has():
    items = [{"name": "Alder Wool Coat"}, {"name": "Glen Trail Runner"}, {"name": "Isle Wool Beanie"}]
    cart = {**order(), "items": items}
    event = order_event({"operationType": "insert", "fullDocument": cart})
    assert (event["product"], event["lines"]) == ("Alder Wool Coat", 3)


JEANS_ROW = {"_id": "J40@WH-EU-MAD", "sku": "J40", "warehouse": "WH-EU-MAD", "region": "EU", "onHand": 5, "reserved": 0}
WAITING = [
    {"name": "Juniper Denim Jeans", "color": "indigo", "size": "40", "channel": "mira"},
    {"name": "Juniper Denim Jeans", "color": "indigo", "size": "40", "channel": "whatsapp"},
]


class Requests:
    def __init__(self, waiting):
        self.waiting = waiting
        self.queries = []

    def find(self, query, fields=None):
        self.queries.append(query)
        return list(self.waiting)


def feed_with_requests(waiting) -> LiveFeed:
    return LiveFeed({"inventory": Collection(), "restock_requests": Requests(waiting)}, clock=lambda: PLACED)


def test_a_variant_back_in_stock_counts_who_waits_by_channel():
    live = feed_with_requests(WAITING)
    event = live.back_in_stock(JEANS_ROW)
    assert (event["kind"], event["product"], event["size"], event["available"]) == (
        Kind.BACK_IN_STOCK,
        "Juniper Denim Jeans",
        "40",
        5,
    )
    assert event["waiting"] == 2 and event["channels"] == {"mira": 1, "whatsapp": 1}
    assert live.database["restock_requests"].queries == [{"sku": "J40", "region": "EU", "status": "waiting"}]


def test_back_in_stock_is_announced_once_until_someone_asks_again():
    live = feed_with_requests(WAITING)
    assert live.back_in_stock(JEANS_ROW) is not None
    assert live.back_in_stock({**JEANS_ROW, "onHand": 4}) is None
    live.translate_restock_request({"operationType": "insert", "fullDocument": {"sku": "J40", "region": "EU"}})
    assert live.back_in_stock(JEANS_ROW) is not None


def test_no_one_waiting_or_still_sold_out_is_not_announced():
    assert feed_with_requests([]).back_in_stock(JEANS_ROW) is None
    assert feed_with_requests(WAITING).back_in_stock({**JEANS_ROW, "onHand": 0}) is None


def test_a_restock_request_and_a_report_reach_the_panel():
    request = {"customerId": "CUS-0001", "region": "EU", "name": "Juniper Denim Jeans", "size": "40", "channel": "mira"}
    event = feed_with_requests([]).translate_restock_request({"operationType": "insert", "fullDocument": request})
    assert (event["kind"], event["channel"], event["size"]) == (Kind.RESTOCK_REQUEST, "mira", "40")
    report = {"customerId": "CUS-0001", "region": "EU", "name": "Alder Wool Coat", "reason": "price"}
    assert report_event({"operationType": "insert", "fullDocument": report})["reason"] == "price"
