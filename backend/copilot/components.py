"""Which part of the demo is down, and why: one answer for the log, /api/health, Grafana and the store.

Components the API depends on:
- atlas: the MongoDB Atlas cluster, seen through the copilot_app connection.
- agent: the LangGraph agent object; it cannot be built while Atlas or the LLM key is missing.
- llm: the OpenAI chat model the agent answers with.
- voyage: Voyage AI, the long-term memory's semantic search (optional).

The API itself is up whenever /api/health answers. When it does not, the store says so (the browser
gets no answer or the proxy's 502), and Grafana sees the scrape target down (up{job="retail-api"} == 0).

Atlas is checked by a background probe, never inside a request: a paused or unreachable cluster makes
each command wait the driver's 15 s server selection, and /api/health must answer at once.
A request that fails on a component marks it down as well, so the log does not wait for the next probe.
"""

import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum

from pymongo import MongoClient
from pymongo.errors import (
    AutoReconnect,
    ConfigurationError,
    OperationFailure,
    PyMongoError,
    ServerSelectionTimeoutError,
)

log = logging.getLogger("copilot.components")

PROBE_INTERVAL_SECONDS = 15
CHECKING = "checking"  # before the first probe answers
AUTH_FAILED_CODE = 18
UNAUTHORIZED_CODE = 13
DETAIL_CHARS = 200  # the driver's own words, for the log only; they carry host names, never passwords


class Component(StrEnum):
    ATLAS = "atlas"
    AGENT = "agent"
    LLM = "llm"
    VOYAGE = "voyage"


# What the log and the screen call each component.
LABELS = {
    Component.ATLAS: "MongoDB Atlas (database)",
    Component.AGENT: "Agent (LangGraph)",
    Component.LLM: "LLM (OpenAI)",
    Component.VOYAGE: "Voyage AI (memory search)",
}


@dataclass(frozen=True)
class Status:
    state: str  # "up" | "down" | "off" (not configured) | "checking"
    reason: str  # short and fixed per cause; empty when up
    since: datetime

    @property
    def up(self) -> bool:
        return self.state == "up"

    def view(self) -> dict:
        return {"state": self.state, "reason": self.reason, "since": self.since.isoformat()}


def utc_now() -> datetime:
    return datetime.now(UTC)


def atlas_reason(error: Exception) -> str:
    """The cause of an Atlas failure, in the words an operator acts on."""
    if isinstance(error, ConfigurationError):
        return "cluster address does not resolve (DNS): wrong MONGODB_HOST, cluster deleted, or no network"
    if isinstance(error, OperationFailure) and error.code == AUTH_FAILED_CODE:
        return "authentication failed: database user or password changed"
    if isinstance(error, OperationFailure) and error.code == UNAUTHORIZED_CODE:
        return "user lacks a privilege it needs (role changed)"
    words = str(error).lower()
    if "refused" in words:
        return "connection refused by the cluster"
    if "ssl" in words or "certificate" in words or "tls" in words:
        return "TLS handshake failed"
    if isinstance(error, ServerSelectionTimeoutError):
        return "no answer in time: cluster paused, this server's IP not in the Atlas access list, or network down"
    if isinstance(error, AutoReconnect):
        return "connection lost mid-command: cluster paused or restarting, election running, or network down"
    return f"driver error {type(error).__name__}"


def driver_detail(error: Exception) -> str:
    return " ".join(str(error).split())[:DETAIL_CHARS]


class ComponentBoard:
    """The state of each component. Logs only the changes: one line when it goes down, one when it is back."""

    def __init__(self, on_change: Callable[[Component, bool], None] = lambda component, up: None, clock=utc_now):
        self._clock = clock
        self._on_change = on_change
        self._lock = threading.Lock()
        self._states = {component: Status(CHECKING, "", clock()) for component in Component}

    def mark_up(self, component: Component) -> None:
        self._set(component, Status("up", "", self._clock()))

    def mark_off(self, component: Component, reason: str) -> None:
        self._set(component, Status("off", reason, self._clock()))

    def mark_down(self, component: Component, reason: str, detail: str = "") -> None:
        self._set(component, Status("down", reason, self._clock()), detail)

    def status(self, component: Component) -> Status:
        with self._lock:
            return self._states[component]

    def snapshot(self) -> dict[str, dict]:
        with self._lock:
            return {component.value: status.view() for component, status in self._states.items()}

    def _set(self, component: Component, new: Status, detail: str = "") -> None:
        with self._lock:
            old = self._states[component]
            if (old.state, old.reason) == (new.state, new.reason):
                return
            if old.state == new.state:  # same state, new cause: the outage still started back then
                new = Status(new.state, new.reason, old.since)
            self._states[component] = new
        self._log_change(component, old, new, detail)
        self._on_change(component, new.up)

    def _log_change(self, component: Component, old: Status, new: Status, detail: str) -> None:
        label = LABELS[component]
        if new.state == "down":
            log.error("COMPONENT DOWN %s: %s%s", label, new.reason, f" | driver: {detail}" if detail else "")
        elif new.state == "off":
            log.warning("COMPONENT OFF %s: %s", label, new.reason)
        elif old.state == "down":
            seconds = (new.since - old.since).total_seconds()
            log.warning("COMPONENT UP %s again, %.0f s after it was seen down", label, seconds)
        else:
            log.info("component up: %s", label)


def check_atlas(client: MongoClient, board: ComponentBoard) -> None:
    """One ping on the copilot_app connection; waits at most the driver's server selection."""
    record_ping(board, ping_failure(client))


def record_ping(board: ComponentBoard, failure: Exception | None) -> None:
    if failure is None:
        board.mark_up(Component.ATLAS)
    else:
        board.mark_down(Component.ATLAS, atlas_reason(failure), driver_detail(failure))


def ping_failure(client: MongoClient) -> Exception | None:
    try:
        client.admin.command("ping")
    except (PyMongoError, ConfigurationError) as error:
        return error
    return None


class AtlasProbe:
    """Pings Atlas every PROBE_INTERVAL_SECONDS on a daemon thread, so /api/health reads the last answer."""

    def __init__(self, client: MongoClient, board: ComponentBoard, interval: float = PROBE_INTERVAL_SECONDS):
        self._client = client
        self._board = board
        self._interval = interval
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="atlas-probe", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _run(self) -> None:
        while not self._stop.wait(self._interval):  # the first check ran at start-up
            failure = ping_failure(self._client)
            if self._stop.is_set():  # the API is shutting down and closed the client mid-ping
                return
            record_ping(self._board, failure)
