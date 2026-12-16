"""Events of the last 24 h and the panel's own checks (findings). Pure."""
from dataclasses import dataclass
from datetime import datetime, timedelta

from .links import IN_PROGRESS, PullRequest
from .notes import Judged
from .view import now_rows


@dataclass(frozen=True)
class Event:
    at: datetime
    kind: str
    text: str


def events(prs: list[PullRequest], judged: list[Judged], now: datetime) -> list[Event]:
    since = now - timedelta(hours=24)
    out = []
    for p in prs:
        if p.merged_at and p.merged_at >= since:
            out.append(Event(p.merged_at, "merge", f"#{p.number} merged: {p.title}"))
        if p.state == "OPEN" and p.checks == "fail":
            out.append(Event(now, "CI failed", f"#{p.number} {p.title}"))
    for j in judged:
        n = j.note
        if n.written_at and n.written_at >= since:
            out.append(Event(n.written_at, n.tag.lower(), f"{n.subject}: {n.what if n.tag == 'YOU' else n.text}"))
    return sorted(out, key=lambda e: e.at, reverse=True)


@dataclass(frozen=True)
class Finding:
    check: str
    detail: str


def findings(st, plan, prs: list[PullRequest], machines) -> tuple[list[Finding], int]:
    """Returns (findings, number of checks). Each check says what it found when it fails."""
    out: list[Finding] = []
    checks = 0
    checks += 1
    if st.github_stale:
        out.append(Finding("GitHub answered", "the pull request list is old or was never read"))
    checks += 1
    open_prs = [p.number for p in prs if p.state == "OPEN"]
    shown = [r.pr for r in now_rows(st, plan, prs)]
    for n in open_prs:
        if shown.count(n) == 0:
            out.append(Finding("every open PR shows in Now", f"#{n} is missing"))
    checks += 1
    in_progress = sum(1 for s in st.tasks.values() if s.state == IN_PROGRESS)
    if in_progress and not any(r.sprint != "EX" for r in now_rows(st, plan, prs)):
        out.append(Finding("task counts match Now", f"{in_progress} in progress but none in Now"))
    checks += 1
    if st.refused_notes:
        out.append(Finding("notes understood", f"{len(st.refused_notes)} refused lines in notes.txt"))
    checks += 1
    if machines and machines.vps.connected and machines.vps.error:
        out.append(Finding("VPS answered", machines.vps.error))
    checks += 1
    if machines and machines.github.error:
        out.append(Finding("GitHub Actions answered", machines.github.error))
    return out, checks
