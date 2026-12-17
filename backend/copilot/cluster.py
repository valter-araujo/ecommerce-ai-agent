"""Which member is the primary, and when it changed: the evidence for the live failover scene (DIF-04).

The driver already watches the replica set (one monitor thread per member). PrimaryWatch
listens to those topology events, so knowing the primary costs no extra query to Atlas.
"""

import threading
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone

from pymongo import monitoring
from pymongo.server_type import SERVER_TYPE

KEPT_CHANGES = 20


@dataclass(frozen=True)
class PrimaryChange:
    at: datetime
    old: str | None  # "host:port"; None = no primary (election running)
    new: str | None

    def view(self) -> dict:
        return {"at": self.at.isoformat(), "old": self.old, "new": self.new}


def primary_of(description) -> str | None:
    """The primary's "host:port" in a pymongo TopologyDescription, or None while there is none."""
    for (host, port), server in description.server_descriptions().items():
        if server.server_type == SERVER_TYPE.RSPrimary:
            return f"{host}:{port}"
    return None


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class PrimaryWatch(monitoring.TopologyListener):
    """Keeps the current primary and the last changes. The driver calls it from its monitor threads."""

    def __init__(self, clock=utc_now):
        self._clock = clock
        self._lock = threading.Lock()
        self._primary: str | None = None
        self._seen_a_primary = False  # the first primary found at start-up is not a change
        self._changes: deque[PrimaryChange] = deque(maxlen=KEPT_CHANGES)

    def opened(self, event) -> None:
        pass

    def closed(self, event) -> None:
        pass

    def description_changed(self, event) -> None:
        self.observe(primary_of(event.new_description))

    def observe(self, primary: str | None) -> None:
        with self._lock:
            if primary == self._primary:
                return
            if self._seen_a_primary:
                self._changes.append(PrimaryChange(self._clock(), self._primary, primary))
            self._primary = primary
            self._seen_a_primary = self._seen_a_primary or primary is not None

    @property
    def primary(self) -> str | None:
        with self._lock:
            return self._primary

    def changes(self) -> list[PrimaryChange]:
        with self._lock:
            return list(self._changes)

    def snapshot(self) -> dict:
        """What the screen shows: the primary now and the last changes, oldest first."""
        with self._lock:
            return {"primary": self._primary, "changes": [change.view() for change in self._changes]}
