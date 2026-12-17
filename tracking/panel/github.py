"""Read pull requests with `gh`. On failure, keep the last good answer with its real age."""
import json
import os
import subprocess
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone

from . import config
from .links import PullRequest

@dataclass(frozen=True)
class Reading:
    prs: list[PullRequest]
    read_at: datetime | None  # None: never read
    error: str = ""

    def stale(self, now: datetime) -> bool:
        return self.read_at is None or \
            (now - self.read_at).total_seconds() > config.GITHUB_STALE_AFTER_S


def _checks(rollup: list[dict]) -> str:
    if not rollup:
        return "none"
    states = {(c.get("conclusion") or c.get("state") or c.get("status") or "").upper() for c in rollup}
    if states & {"FAILURE", "ERROR", "TIMED_OUT", "CANCELLED", "ACTION_REQUIRED"}:
        return "fail"
    if states & {"PENDING", "QUEUED", "IN_PROGRESS", "EXPECTED", ""}:
        return "pending"
    return "pass"


def _parse_time(s: str | None) -> datetime | None:
    return datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None


def to_prs(raw: list[dict]) -> list[PullRequest]:
    return [PullRequest(
        number=r["number"], title=r.get("title", ""), branch=r.get("headRefName", ""),
        state=r.get("state", "OPEN"), merged_at=_parse_time(r.get("mergedAt")),
        body=r.get("body") or "", is_draft=bool(r.get("isDraft")),
        checks=_checks(r.get("statusCheckRollup") or []),
        conflict=r.get("mergeable") == "CONFLICTING",
        created_at=_parse_time(r.get("createdAt")), closed_at=_parse_time(r.get("closedAt")), merge_sha=r.get("mergeCommit") or "") for r in raw]


def _save_cache(path: str, raw: list[dict], read_at: datetime) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump({"read_at": read_at.isoformat(), "prs": raw}, fh)
    os.replace(tmp, path)


def _load_cache(path: str) -> tuple[list[dict], datetime | None]:
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        return data["prs"], datetime.fromisoformat(data["read_at"])
    except (OSError, ValueError, KeyError):
        return [], None


def _gh_json(run, path: str):
    out = run(["gh", "api", path], capture_output=True, text=True,
              timeout=config.GITHUB_TIMEOUT_S, check=True)
    return json.loads(out.stdout)


def _from_rest(run, pulls: list[dict]) -> list[dict]:
    """Shape REST answers like `gh pr list --json` so to_prs reads both."""
    raw = []
    for p in pulls:
        state = "MERGED" if p.get("merged_at") else ("OPEN" if p["state"] == "open" else "CLOSED")
        item = {"number": p["number"], "title": p["title"], "headRefName": p["head"]["ref"],
                "state": state, "mergedAt": p.get("merged_at"), "isDraft": p.get("draft", False),
                "body": p.get("body") or "", "statusCheckRollup": [], "mergeable": None,
                "createdAt": p.get("created_at"), "closedAt": p.get("closed_at"),
                "mergeCommit": p.get("merge_commit_sha") if state == "MERGED" else ""}
        if state == "OPEN":
            runs = _gh_json(run, f"repos/{config.REPO}/commits/{p['head']['sha']}/check-runs")
            item["statusCheckRollup"] = [{"conclusion": (r.get("conclusion") or r.get("status") or "")}
                                         for r in runs.get("check_runs", [])]
            detail = _gh_json(run, f"repos/{config.REPO}/pulls/{p['number']}")
            if detail.get("mergeable_state") == "dirty":
                item["mergeable"] = "CONFLICTING"
        raw.append(item)
    return raw


PAGE_SIZE = 100
MAX_PAGES = 10  # 1,000 pull requests: far more than this demo will ever have


def _all_pulls(run) -> list[dict]:
    """Every pull request, page by page: one page of 100 dropped the oldest ones (PR 1 and PR 3 carry the base tasks)."""
    pulls: list[dict] = []
    for page in range(1, MAX_PAGES + 1):
        batch = _gh_json(run, f"repos/{config.REPO}/pulls?state=all&per_page={PAGE_SIZE}&page={page}")
        pulls += batch
        if len(batch) < PAGE_SIZE:
            break
    return pulls


def read_prs(cache_path: str, run=subprocess.run, now: datetime | None = None) -> Reading:
    """Uses the REST API through `gh api`, so it needs only an authenticated gh."""
    now = now or datetime.now(timezone.utc)
    try:
        pulls = _all_pulls(run)
        raw = _from_rest(run, pulls)
        _save_cache(cache_path, raw, now)
        return Reading(to_prs(raw), now)
    except (subprocess.SubprocessError, OSError, ValueError, KeyError) as exc:
        raw, read_at = _load_cache(cache_path)
        return Reading(to_prs(raw), read_at, error=type(exc).__name__)
