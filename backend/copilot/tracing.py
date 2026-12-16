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


def traced(node_name: str):
    """Decorator: time the node and log its trace events as JSON."""

    def wrap(fn):
        @wraps(fn)
        def run(state, *args, **kwargs):
            started = time.perf_counter()
            update = fn(state, *args, **kwargs)
            elapsed_ms = round((time.perf_counter() - started) * 1000, 1)
            new_events = [item for item in update.get("trace", []) if "ms" not in item]
            for item in new_events:
                item["ms"] = elapsed_ms
            log.info(json.dumps({"node": node_name, "ms": elapsed_ms, "events": new_events}, default=str))
            return update

        return run

    return wrap
