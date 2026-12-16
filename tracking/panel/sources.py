"""Optional sources the original panel had: Claude plan usage (Limits) and agents (threads).

Each is a JSON file in tracking/.panel-cache/ written by something outside the panel.
When the file is missing the panel says "not connected"; it never makes up a value.

usage.json:  {"read_at": "<ISO UTC>", "windows": [{"label": "5 h", "pct": 38, "resets_at": "<ISO UTC>"}]}
agents.json: {"read_at": "<ISO UTC>", "agents": [{"name": "...", "where": "cloud|local",
              "state": "working|waits for you|waits for review", "pr": 12, "reason": "..."}]}
"""
import json
import os
from dataclasses import dataclass, field
from datetime import datetime

USAGE_WHY = "not connected: no source of the Claude plan usage on this Mac yet"
AGENTS_WHY = "not connected: the project's threads are not readable from this Mac yet"


@dataclass
class Optional:
    connected: bool
    why: str = ""
    read_at: datetime | None = None
    items: list[dict] = field(default_factory=list)


def _read(path: str, key: str, why: str) -> Optional:
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        return Optional(True, read_at=datetime.fromisoformat(data["read_at"]), items=list(data[key]))
    except (OSError, ValueError, KeyError, TypeError):
        return Optional(False, why=why)


def read_usage(cache_dir: str) -> Optional:
    return _read(os.path.join(cache_dir, "usage.json"), "windows", USAGE_WHY)


def read_agents(cache_dir: str) -> Optional:
    return _read(os.path.join(cache_dir, "agents.json"), "agents", AGENTS_WHY)
