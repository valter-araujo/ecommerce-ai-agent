"""Limits (the Claude plan usage) and Agents, read from real sources only.

Usage: the same reading the reference panel uses, `claude -p "/usage"`, which the Claude CLI answers itself
with its own login (no model call, no token here). The reading is a small JSON file:
  {"ts": <epoch>, "five": 38, "five_resets": "<ISO UTC>", "week": 44, "week_resets": "<ISO UTC>", "fable": 28}
The panel reads it from `usage_file` in tracking/.panel-local.json (for example the file another panel on this Mac
already refreshes), else from tracking/.panel-cache/claude-usage.json, which `python3 -m tracking.panel.usage` writes.

Agents: the threads' branches on GitHub (`claude/...` and task branches `t/...`): a commit pushed in the last 15 minutes means the thread works,
an open pull request is a wait (counted, not an agent), a push in the last 2 hours without a PR is recent work. Each one shows what it is doing
(its PR title, else its last commit) and the CI of its newest run. Claude sessions on this Mac come from `claude agents --json`.
The list of the project's cloud threads is not readable from the Mac.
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
# threads push to claude/<name>; a task taken by its id pushes to t/<id> (see plan.md)
AGENT_PREFIXES = ("claude/", "t/")
ACTIVE_WINDOW = timedelta(hours=2)  # a push in this window without a PR is listed as recent work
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


_COMMITS: dict[str, tuple[str, str]] = {}  # sha -> (committer date, first line); a commit never changes, so --watch asks once


def _commit(gh, sha: str) -> tuple[datetime, str]:
    if sha not in _COMMITS:
        commit = gh(f"repos/{config.REPO}/commits/{sha}")["commit"]
        _COMMITS[sha] = (commit["committer"]["date"], (commit.get("message") or "").splitlines()[0] if commit.get("message") else "")
    date, message = _COMMITS[sha]
    return datetime.fromisoformat(date.replace("Z", "+00:00")), message


def _ci_by_branch(gh) -> dict[str, str]:
    """The newest workflow run of each branch: running, queued, passed or failed."""
    out: dict[str, str] = {}
    for r in gh(f"repos/{config.REPO}/actions/runs?per_page=50").get("workflow_runs", []):
        branch = r.get("head_branch") or ""
        if branch in out:
            continue
        status, conclusion = r.get("status"), r.get("conclusion")
        out[branch] = ("running" if status == "in_progress" else "queued" if status in ("queued", "waiting", "pending")
                       else "passed" if conclusion == "success" else "skipped" if conclusion == "skipped"
                       else conclusion or status or "")
    return out


def _agent_state(at: datetime, has_pr: bool, now: datetime) -> str | None:
    """working = push in 15 min; PR open = a wait; recent = push in 2 h, no PR; anything older is a free slot."""
    if now - at <= WORKING_WINDOW:
        return "working"
    if has_pr:
        return "PR open"
    return "recent" if now - at <= ACTIVE_WINDOW else None


def read_agents(now: datetime, run=subprocess.run) -> Optional:
    def gh(path: str):
        out = run(["gh", "api", path], capture_output=True, text=True, timeout=config.GITHUB_TIMEOUT_S, check=True)
        return json.loads(out.stdout)

    try:
        branches = [b for b in gh(f"repos/{config.REPO}/branches?per_page=100") if b["name"].startswith(AGENT_PREFIXES)]
        open_prs = {p["head"]["ref"]: p for p in gh(f"repos/{config.REPO}/pulls?state=open&per_page=100")}
        # a branch whose last commit already went into a merged PR is finished work, not an agent
        done_shas = {p["head"]["sha"] for p in gh(f"repos/{config.REPO}/pulls?state=closed&per_page=100") if p.get("merged_at")}
        ci = _ci_by_branch(gh)
        items = []
        for b in branches:
            sha, name = b["commit"]["sha"], b["name"]
            pr = open_prs.get(name)
            if pr is None and sha in done_shas:
                continue
            at, message = _commit(gh, sha)
            state = _agent_state(at, pr is not None, now)
            if state is None:
                continue
            items.append({"name": name.removeprefix("claude/"), "where": "cloud", "state": state,
                          "pr": pr["number"] if pr else None, "last_push": at.isoformat(),
                          "doing": pr["title"] if pr else message, "last_commit": message, "ci": ci.get(name, "")})
    except (subprocess.SubprocessError, OSError, ValueError, KeyError, TypeError) as exc:
        return Optional(False, why=f"GitHub branches not read ({type(exc).__name__})")
    return Optional(True, read_at=now, items=items, source="GitHub branches claude/* and t/*, pull requests, workflow runs")


SESSIONS_TIMEOUT_S = 20  # the reference panel measured 0.15 s on a free Mac and over 6 s at load 25


def _inside(path: str, root: str) -> bool:
    return path == root or path.startswith(root + os.sep)


def read_local_sessions(repo_root: str, now: datetime, run=subprocess.run) -> Optional:
    """Claude sessions on this computer working in this repository (`claude agents --json`, read only)."""
    try:
        out = run(["claude", "agents", "--json"], capture_output=True, text=True, timeout=SESSIONS_TIMEOUT_S, check=True)
        sessions = json.loads(out.stdout or "[]")
    except (subprocess.SubprocessError, OSError, ValueError) as exc:
        return Optional(False, why=f"claude agents --json gave no answer ({type(exc).__name__})")
    root = os.path.realpath(repo_root)
    items = [{"name": s.get("name") or "session", "state": s.get("status") or "", "cwd": s.get("cwd") or ""}
             for s in sessions if _inside(os.path.realpath(s.get("cwd") or "/"), root)]
    return Optional(True, read_at=now, items=items, source="claude agents --json")
