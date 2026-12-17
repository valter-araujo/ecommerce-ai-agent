"""What the projector sees live (DIF-10): change streams on orders and inventory.

One change stream per collection, opened once by the API as retail_ro (read-only: find and
changeStream on those two collections). Each change becomes a small event for the screen:
a new order, an order that moved status (the Atlas Trigger), or a stock row that changed.
The API pushes the events to the projector over Server-Sent Events (GET /api/live).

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


class Kind:
    ORDER_PLACED = "order_placed"
    ORDER_STATUS = "order_status"
    STOCK = "stock"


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
        self.connected = {db.ORDERS: False, db.INVENTORY: False}

    def start(self) -> None:
        self.remember_offer_stock()
        for collection, pipeline, translate in (
            (db.ORDERS, ORDER_CHANGES, order_event),
            (db.INVENTORY, STOCK_CHANGES, self.translate_stock),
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
