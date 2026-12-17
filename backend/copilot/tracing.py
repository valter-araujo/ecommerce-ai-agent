"""Per-node logging and the "Atlas I/O" trace shown next to the chat.

Each node appends events saying what it read or wrote in Atlas. The same
events are logged as one JSON line per node, so the flow is visible live.
"""

import json
import logging
import time
from functools import wraps

log = logging.getLogger("copilot.graph")


def event(node: str, op: str, collection: str | None, detail: dict) -> dict:
    """op: read | write | decide | llm"""
    return {"node": node, "op": op, "collection": collection, "detail": detail}


def traced(node):
    """Decorator for a node method: time it, stamp its new trace events, log them as JSON."""

    @wraps(node)
    def run(self, state, *args, **kwargs):
        started = time.perf_counter()
        update = node(self, state, *args, **kwargs)
        elapsed = elapsed_ms(started)
        new_events = [item for item in update.get("trace", []) if "node_ms" not in item]
        for item in new_events:
            item.setdefault("ms", elapsed)  # a node that times each read keeps its own ms per row
            item["node_ms"] = elapsed  # wall time of the whole node, the same on all its rows
        log.info(json.dumps({"node": node.__name__, "ms": elapsed, "events": new_events}, default=str))
        return update

    return run


def elapsed_ms(started: float) -> float:
    return round((time.perf_counter() - started) * 1000, 1)
