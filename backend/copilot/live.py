"""What the operations panel sees live (DIF-10): change streams on orders, inventory and store feedback.

One change stream per collection, opened once by the API as retail_ro (read-only: find and
changeStream on those collections). Each change becomes a small event for the screen:
a new order, an order that moved status (the Atlas Trigger), a stock row that changed, a
shopper who asked to be told when a sold-out item arrives («Avise-me»), a product report,
or a sold-out variant that came back while shoppers were waiting for it.
The API pushes the events to the operations panel over Server-Sent Events (GET /api/live).

The stream remembers its resume token: after a network error or a primary election it
reopens where it stopped, so no purchase is missed (the oplog keeps the history).
"""

import logging
import threading
from collections import deque
from collections.abc import Callable
from datetime import datetime, timezone

from pymongo.database import Database
from pymongo.errors import OperationFailure, PyMongoError

from copilot import db
from copilot.checkout import LOW_STOCK_AT, OFFER_SKU, OFFER_WAREHOUSE

log = logging.getLogger("copilot.live")

KEPT_EVENTS = 20  # a projector that connects late still sees the latest purchases
# After an error the stream reopens after 2 s, then 4, 8... up to 60 s, so a long outage
# (wrong role, cluster paused) does not hammer Atlas; a stream that opens resets the wait.
REOPEN_FIRST_SECONDS = 2
REOPEN_MAX_SECONDS = 60
# The resume token points to history the oplog no longer has: start again from now.
CHANGE_STREAM_HISTORY_LOST = 286
WAIT_FOR_CHANGE_MS = 1000  # how long one getMore waits; also how fast stop() is noticed
ORDER_CHANGES = [{"$match": {"operationType": {"$in": ["insert", "update", "replace"]}}}]
STOCK_CHANGES = [{"$match": {"operationType": {"$in": ["update", "replace"]}}}]
# Asking again replaces the request (same _id); a cancel is a delete, which the panel does not show.
RESTOCK_CHANGES = [{"$match": {"operationType": {"$in": ["insert", "replace"]}}}]
REPORT_CHANGES = [{"$match": {"operationType": "insert"}}]
WAITING_FIELDS = {"name": 1, "color": 1, "size": 1, "channel": 1}


class Kind:
    ORDER_PLACED = "order_placed"
    ORDER_STATUS = "order_status"
    STOCK = "stock"
    RESTOCK_REQUEST = "restock_request"
    REPORT = "report"
    BACK_IN_STOCK = "back_in_stock"


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def committed_at(change: dict) -> datetime | None:
    """wallTime: when the write was committed on the primary (MongoDB 6.0+)."""
    wall = change.get("wallTime")
    return wall.replace(tzinfo=timezone.utc) if wall and wall.tzinfo is None else wall


def order_event(change: dict) -> dict | None:
    order = change.get("fullDocument")
    if order is None:  # deleted before the lookup (e.g. make stock-reset)
        return None
    item = order["items"][0] if order.get("items") else {}
    history = order.get("statusHistory", [])
    placed = change["operationType"] == "insert"
    return {
        "kind": Kind.ORDER_PLACED if placed else Kind.ORDER_STATUS,
        "order_id": order["_id"],
        "customer_id": order.get("customerId"),
        "region": order.get("region"),
        "product": item.get("name"),
        "lines": len(order.get("items", [])),  # a cart order shows "Coat + 2"
        "color": item.get("color"),
        "size": item.get("size"),
        "total": order.get("totals", {}).get("total"),
        "currency": order.get("totals", {}).get("currency"),
        "status": order.get("status"),
        "previous_status": history[-2]["status"] if len(history) >= 2 else None,
        "by": history[-1].get("by") if history else None,
        "source": order.get("source"),
    }


def stock_event(change: dict, before: int | None) -> dict | None:
    row = change.get("fullDocument")
    if row is None:
        return None
    available = row["onHand"] - row["reserved"]
    return {
        "kind": Kind.STOCK,
        "stock_id": row["_id"],
        "sku": row["sku"],
        "warehouse": row["warehouse"],
        "region": row["region"],
        "available": available,
        "before": before,
        "low_stock": available <= LOW_STOCK_AT,
    }


def restock_request_event(change: dict) -> dict | None:
    request = change.get("fullDocument")
    if request is None:
        return None
    return {
        "kind": Kind.RESTOCK_REQUEST,
        "customer_id": request.get("customerId"),
        "region": request.get("region"),
        "product": request.get("name"),
        "color": request.get("color"),
        "size": request.get("size"),
        "channel": request.get("channel"),
    }


def report_event(change: dict) -> dict | None:
    report = change.get("fullDocument")
    if report is None:
        return None
    return {
        "kind": Kind.REPORT,
        "customer_id": report.get("customerId"),
        "region": report.get("region"),
        "product": report.get("name"),
        "reason": report.get("reason"),
    }


def back_in_stock_event(stock: dict, waiting: list[dict]) -> dict:
    """A sold-out variant came back: who was waiting for it, by channel. Nobody is really messaged."""
    first = waiting[0]
    channels: dict[str, int] = {}
    for request in waiting:
        channels[request["channel"]] = channels.get(request["channel"], 0) + 1
    return {
        "kind": Kind.BACK_IN_STOCK,
        "sku": stock["sku"],
        "warehouse": stock["warehouse"],
        "region": stock["region"],
        "product": first.get("name"),
        "color": first.get("color"),
        "size": first.get("size"),
        "available": stock["available"],
        "waiting": len(waiting),
        "channels": channels,
    }


def next_wait(seconds: float) -> float:
    return min(seconds * 2, REOPEN_MAX_SECONDS)


class LiveFeed:
    """Reads the change streams in background threads and keeps the latest events for the screen."""

    def __init__(self, database: Database, clock: Callable[[], datetime] = utc_now):
        self.database = database
        self.clock = clock
        self.events: deque[dict] = deque(maxlen=KEPT_EVENTS)
        self.listeners: list[Callable[[dict], None]] = []
        self.available: dict[str, int] = {}  # stock_id -> last units seen, for "2 -> 1"
        self.lock = threading.Lock()
        self.stopping = threading.Event()
        self.threads: list[threading.Thread] = []
        self.announced: set[str] = set()  # "sku@region" already announced back in stock
        self.connected = {name: False for name in (db.ORDERS, db.INVENTORY, *db.STORE_FEEDBACK)}

    def start(self) -> None:
        self.remember_offer_stock()
        for collection, pipeline, translate in (
            (db.ORDERS, ORDER_CHANGES, order_event),
            (db.INVENTORY, STOCK_CHANGES, self.translate_stock),
            (db.RESTOCK_REQUESTS, RESTOCK_CHANGES, self.translate_restock_request),
            (db.PRODUCT_REPORTS, REPORT_CHANGES, report_event),
        ):
            thread = threading.Thread(
                target=self.follow, args=(collection, pipeline, translate), name=f"live-{collection}", daemon=True
            )
            thread.start()
            self.threads.append(thread)

    def stop(self) -> None:
        self.stopping.set()
        for thread in self.threads:
            thread.join(timeout=WAIT_FOR_CHANGE_MS / 1000 + 1)

    def remember_offer_stock(self) -> None:
        """Units of the product on offer now, so its first change already shows "before -> after"."""
        ids = [f"{OFFER_SKU}@{warehouse}" for warehouse in OFFER_WAREHOUSE.values()]
        try:
            for row in self.database[db.INVENTORY].find({"_id": {"$in": ids}}):
                self.available[row["_id"]] = row["onHand"] - row["reserved"]
        except PyMongoError as error:
            log.warning("live feed: offer stock not read (%s)", type(error).__name__)

    def follow(self, collection: str, pipeline: list[dict], translate: Callable[[dict], dict | None]) -> None:
        """Watch one collection until stop(); after an error, reopen from the last resume token, with backoff."""
        resume_token = None
        wait = REOPEN_FIRST_SECONDS
        while not self.stopping.is_set():
            try:
                with self.database[collection].watch(
                    pipeline,
                    full_document="updateLookup",
                    resume_after=resume_token,
                    max_await_time_ms=WAIT_FOR_CHANGE_MS,
                ) as stream:
                    self.connected[collection] = True
                    wait = REOPEN_FIRST_SECONDS
                    while not self.stopping.is_set():
                        change = stream.try_next()
                        if change is not None:
                            self.publish(translate(change), change)
                            self.after(collection, change)
                        resume_token = stream.resume_token
            except PyMongoError as error:
                self.connected[collection] = False
                if isinstance(error, OperationFailure) and error.code == CHANGE_STREAM_HISTORY_LOST:
                    resume_token = None
                log.warning("live feed %s: %s; reopening in %s s", collection, type(error).__name__, wait)
                self.stopping.wait(wait)
                wait = next_wait(wait)
        self.connected[collection] = False

    def translate_stock(self, change: dict) -> dict | None:
        row = change.get("fullDocument") or {}
        with self.lock:
            before = self.available.get(row.get("_id"))
            event = stock_event(change, before)
            if event:
                self.available[event["stock_id"]] = event["available"]
        return event

    def translate_restock_request(self, change: dict) -> dict | None:
        """A new request opens the way for a new "back in stock" of that variant."""
        request = change.get("fullDocument") or {}
        with self.lock:
            self.announced.discard(f"{request.get('sku')}@{request.get('region')}")
        return restock_request_event(change)

    def after(self, collection: str, change: dict) -> None:
        """A stock change may also mean that a sold-out variant came back for shoppers who wait."""
        if collection != db.INVENTORY:
            return
        event = self.back_in_stock(change.get("fullDocument") or {})
        if event is not None:
            self.publish(event, change)

    def back_in_stock(self, row: dict) -> dict | None:
        if not row or row["onHand"] - row["reserved"] <= 0:
            return None
        key = f"{row['sku']}@{row['region']}"
        with self.lock:
            if key in self.announced:
                return None
        query = {"sku": row["sku"], "region": row["region"], "status": "waiting"}
        try:
            waiting = list(self.database[db.RESTOCK_REQUESTS].find(query, WAITING_FIELDS))
        except PyMongoError as error:
            log.warning("live feed: restock requests not read (%s)", type(error).__name__)
            return None
        if not waiting:
            return None
        with self.lock:
            self.announced.add(key)
        stock = {**row, "available": row["onHand"] - row["reserved"]}
        return back_in_stock_event(stock, waiting)

    def publish(self, event: dict | None, change: dict) -> None:
        if event is None:
            return
        received = self.clock()
        committed = committed_at(change)
        event = {
            **event,
            "committed_at": committed.isoformat() if committed else None,
            "atlas_to_api_ms": round((received - committed).total_seconds() * 1000) if committed else None,
        }
        with self.lock:
            self.events.append(event)
            listeners = list(self.listeners)
        for listener in listeners:
            listener(event)

    def subscribe(self, listener: Callable[[dict], None]) -> list[dict]:
        """Add a listener; returns the latest events, oldest first, to draw the feed at once."""
        with self.lock:
            self.listeners.append(listener)
            return list(self.events)

    def unsubscribe(self, listener: Callable[[dict], None]) -> None:
        with self.lock:
            if listener in self.listeners:
                self.listeners.remove(listener)

    def status(self) -> dict:
        return {"connected": all(self.connected.values()), "collections": dict(self.connected)}
