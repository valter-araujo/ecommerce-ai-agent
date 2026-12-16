"""Shared view helpers for both renderers: short ids, PR step and status, rows of «Now»."""
import hashlib
from dataclasses import dataclass

from .links import IN_PROGRESS, PullRequest
from .state import State

WEEKDAYS = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]
MONTHS = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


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
    checks = {"pass": "CI verde", "fail": "CI vermelho", "pending": "CI rodando", "none": "sem CI"}[pr.checks]
    return checks + (" · conflito" if pr.conflict else "") + (" · rascunho" if pr.is_draft else "")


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
                detail = pr_detail(pr) + (" · título sem id de tarefa" if e.name.startswith("PR#") else "")
                rows.append(NowRow("EX", pr_status(pr), f"{e.name} {pr.title}", pr_step(pr), n, detail))
    return rows


def day_text(st: State) -> str:
    if st.day_label:
        return st.day_label
    return f"faltam {st.days_left} dias" if st.days_left != 1 else "falta 1 dia"


def stamp_date(st: State) -> str:
    d = st.now_local
    return f"{WEEKDAYS[d.weekday()]} · {d.day} {MONTHS[d.month - 1]}"
