"""Limits (the Claude plan usage) and Agents, read from real sources only.

Usage: the same reading the reference panel uses, `claude -p "/usage"`, which the Claude CLI answers itself
with its own login (no model call, no token here). The reading is a small JSON file:
  {"ts": <epoch>, "five": 38, "five_resets": "<ISO UTC>", "week": 44, "week_resets": "<ISO UTC>", "fable": 28}
The panel reads it from `usage_file` in tracking/.panel-local.json (for example the file another panel on this Mac
already refreshes), else from tracking/.panel-cache/claude-usage.json, which `python3 -m tracking.panel.usage` writes.

Agents: the threads' branches on GitHub (`claude/...`): a commit pushed in the last 15 minutes means the thread works,
an open pull request means it is still active; a branch with neither in the last 2 h is history, not an agent. The list of the project's cloud threads is not readable from the Mac.
"""
import json
import os
import subprocess
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from . import config

USAGE_STALE_AFTER = timedelta(hours=1)
USAGE_WHY = "no usage file yet: run python3 -m tracking.panel.usage, or set usage_file in tracking/.panel-local.json"
WINDOWS = (("five", "5 h", timedelta(hours=5)), ("week", "Week", timedelta(days=7)), ("fable", "Fable", None))
WORKING_WINDOW = timedelta(minutes=15)
ACTIVE_WINDOW = timedelta(hours=2)  # a thread with a push in this window, or an open PR, counts as an agent now
AGENTS_SINCE = timedelta(hours=24)


@dataclass
class Optional:
    connected: bool
    why: str = ""
    read_at: datetime | None = None
    items: list[dict] = field(default_factory=list)
    source: str = ""
    stale: bool = False


def usage_path(tracking_dir: str, local: dict) -> str:
    return os.path.expanduser(local.get("usage_file") or os.path.join(tracking_dir, ".panel-cache", "claude-usage.json"))


def read_usage(path: str, now: datetime) -> Optional:
    """-> one item per window: label, pct, resets_at (ISO or None), passed (0-100 of the window gone, or None)."""
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        read_at = datetime.fromtimestamp(int(data["ts"]), timezone.utc)
    except (OSError, ValueError, KeyError, TypeError):
        return Optional(False, why=USAGE_WHY, source=path)
    items = []
    for key, label, length in WINDOWS:
        if key not in data:
            continue
        resets = data.get(f"{key}_resets")
        passed = None
        if resets and length:
            left = datetime.fromisoformat(resets.replace("Z", "+00:00")) - now
            passed = max(0.0, min(100.0, 100 * (1 - left / length)))
        items.append({"label": label, "pct": float(data[key]), "resets_at": resets, "passed": passed})
    return Optional(True, read_at=read_at, items=items, source=path, stale=now - read_at > USAGE_STALE_AFTER)


_COMMIT_DATES: dict[str, str] = {}  # sha -> committer date; a commit never changes, so --watch asks once per sha


def read_agents(now: datetime, run=subprocess.run) -> Optional:
    def gh(path: str):
        out = run(["gh", "api", path], capture_output=True, text=True, timeout=config.GITHUB_TIMEOUT_S, check=True)
        return json.loads(out.stdout)

    try:
        branches = [b for b in gh(f"repos/{config.REPO}/branches?per_page=100") if b["name"].startswith("claude/")]
        open_heads = {p["head"]["ref"]: p["number"] for p in gh(f"repos/{config.REPO}/pulls?state=open&per_page=100")}
        items = []
        for b in branches:
            sha = b["commit"]["sha"]
            if sha not in _COMMIT_DATES:
                _COMMIT_DATES[sha] = gh(f"repos/{config.REPO}/commits/{sha}")["commit"]["committer"]["date"]
            at = datetime.fromisoformat(_COMMIT_DATES[sha].replace("Z", "+00:00"))
            if now - at > AGENTS_SINCE and b["name"] not in open_heads:
                continue
            # merges need no review here, so an open PR is not "waiting for review"; old branches are history only
            state = ("working" if now - at <= WORKING_WINDOW else
                     "active" if now - at <= ACTIVE_WINDOW else
                     "PR open" if b["name"] in open_heads else "history")
            items.append({"name": b["name"].removeprefix("claude/"), "where": "cloud", "state": state,
                          "pr": open_heads.get(b["name"]), "last_push": at.isoformat()})
    except (subprocess.SubprocessError, OSError, ValueError, KeyError, TypeError) as exc:
        return Optional(False, why=f"GitHub branches not read ({type(exc).__name__})")
    return Optional(True, read_at=now, items=items, source="GitHub branches claude/*")
