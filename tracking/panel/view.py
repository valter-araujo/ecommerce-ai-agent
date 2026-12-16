"""Shared view helpers for both renderers: short ids, PR step and status, rows of «Now»."""
import hashlib
from dataclasses import dataclass

from .links import IN_PROGRESS, PullRequest
from .state import State

WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]


def short_id(prefix: str, text: str) -> str:
    return f"#{prefix}-{hashlib.sha1(text.encode()).hexdigest()[:3].upper()}"


def pr_step(pr: PullRequest) -> str:
    """Step is only a phase of the delivery flow; the state goes in pr_status."""
    if pr.state == "MERGED":
        return "Merge"
    if pr.is_draft:
        return "Build"
    if pr.conflict:
        return "Pull request - conflict"
    return {"fail": "CI - failed", "pending": "CI - running"}.get(pr.checks, "Review")


def pr_status(pr: PullRequest) -> str:
    if pr.checks == "fail" or pr.conflict:
        return "failed"
    if pr.is_draft:
        return "in progress"
    if pr.checks == "pending":
        return "waits for CI"
    return "waits for review"


def pr_detail(pr: PullRequest) -> str:
    checks = {"pass": "CI green", "fail": "CI red", "pending": "CI running", "none": "no CI"}[pr.checks]
    return checks + (" · conflict" if pr.conflict else "") + (" · draft" if pr.is_draft else "")


@dataclass
class NowRow:
    sprint: str
    status: str
    task: str
    step: str
    pr: int
    detail: str


def now_rows(st: State, plan, prs: list[PullRequest]) -> list[NowRow]:
    by_number = {p.number: p for p in prs}
    rows: list[NowRow] = []
    for t in plan.tasks:
        ts = st.tasks[t.id]
        if ts.state != IN_PROGRESS:
            continue
        for n in ts.prs:
            pr = by_number[n]
            rows.append(NowRow(t.sprint, pr_status(pr), f"{t.id} {t.text}", pr_step(pr), n, pr_detail(pr)))
    for e in st.extras:
        if e.state != IN_PROGRESS:
            continue
        for n in e.prs:
            pr = by_number[n]
            if pr.state == "OPEN":
                detail = pr_detail(pr) + (" · no task id in the title" if e.name.startswith("PR#") else "")
                rows.append(NowRow("EX", pr_status(pr), f"{e.name} {pr.title}", pr_step(pr), n, detail))
    return rows


def day_text(st: State) -> str:
    if st.day_label:
        return st.day_label
    return f"{st.days_left} days left" if st.days_left != 1 else "1 day left"


def stamp_date(st: State) -> str:
    d = st.now_local
    return f"{WEEKDAYS[d.weekday()]} · {MONTHS[d.month - 1]} {d.day}"
