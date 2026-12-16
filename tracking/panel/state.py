"""Join plan, pull requests, notes and checklist into one state the renderers draw."""
from dataclasses import dataclass, field
from datetime import datetime

from . import config
from .checklist import Group
from .github import Reading
from .links import IN_PROGRESS, MERGED, WAITING, Extra, TaskState, derive
from .notes import OK, Judged, done_ids
from .plan import Plan


@dataclass(frozen=True)
class Attention:
    id: str
    status: str
    what: str
    why: str
    where: str = ""
    say: str = ""


@dataclass
class State:
    now_local: datetime
    days_left: int
    day_label: str
    plan_approved: bool
    tasks: dict[str, TaskState]
    extras: list[Extra]
    counts: dict[str, int]
    extra_counts: dict[str, int]
    attention: list[Attention]
    notes: list[Judged]
    checklist: list[Group]
    github_read_at: datetime | None
    github_stale: bool
    refused_notes: list[str] = field(default_factory=list)


def day_label(today) -> str:
    if today == config.DEMO_DATE:
        return "DEMO HOJE"
    if today > config.DEMO_DATE:
        return "demo encerrada"
    if today == config.FREEZE_DATE:
        return "congelamento"
    if today == config.DRY_RUN_DATE:
        return "dry run hoje"
    return ""


def build(plan: Plan, reading: Reading, judged: list[Judged], refused: list[str],
          checklist: list[Group], now: datetime) -> State:
    local = now.astimezone(config.TIMEZONE)
    today = local.date()
    start = datetime.combine(config.SPRINT_START, datetime.min.time(), config.TIMEZONE)
    live_notes = [j.note for j in judged if j.verdict == OK]
    tasks, extras = derive(plan, reading.prs, done_ids([j.note for j in judged]), start)

    counts = {k: sum(1 for s in tasks.values() if s.state == k) for k in (MERGED, IN_PROGRESS, WAITING)}
    counts["total"] = len(tasks)
    extra_counts = {k: sum(1 for e in extras if e.state == k) for k in (MERGED, IN_PROGRESS)}
    extra_counts["total"] = len(extras)

    attention: list[Attention] = []
    for n in live_notes:
        if n.tag == "YOU":
            attention.append(Attention(f"#A-{n.subject or 'X'}", "waits for you", n.what,
                                       "pedido ao Valter", n.where, n.say))
    for pr in reading.prs:
        if pr.state != "OPEN":
            continue
        if pr.checks == "fail":
            attention.append(Attention(f"#A-PR{pr.number}", "failed", pr.title, "CI falhou"))
        if pr.conflict:
            attention.append(Attention(f"#A-PR{pr.number}", "failed", pr.title, "conflito com a main"))
    for t in plan.tasks:
        if t.due and t.due < today and tasks[t.id].state != MERGED:
            attention.append(Attention(f"#A-{t.id}", "late", t.text,
                                       f"prazo {t.due:%d/%m} passou e não está merged"))
    stale = reading.stale(now)
    if stale:
        why = "GitHub nunca lido" if reading.read_at is None else \
            f"GitHub sem resposta desde {reading.read_at.astimezone(config.TIMEZONE):%H:%M}"
        attention.append(Attention("#A-GH", "status old", "Lista de PRs", why))

    return State(
        now_local=local, days_left=(config.DEMO_DATE - today).days, day_label=day_label(today),
        plan_approved=plan.approved, tasks=tasks, extras=extras, counts=counts,
        extra_counts=extra_counts, attention=attention, notes=judged, checklist=checklist,
        github_read_at=reading.read_at, github_stale=stale, refused_notes=refused)
