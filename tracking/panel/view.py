"""Shared view helpers for both renderers: short ids, PR step and status, rows of «Now»."""
import hashlib
from dataclasses import dataclass
from datetime import datetime, timedelta

from .links import IN_PROGRESS, MERGED, WAITING, PullRequest, named_ids
from .state import State

WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]


def short_id(prefix: str, text: str) -> str:
    return f"#{prefix}-{hashlib.sha1(text.encode()).hexdigest()[:3].upper()}"


# The real path of a change in this project, from a branch to production. A step the panel cannot measure yet is
# "not connected", like every other source: there is no CI in this repository, no deploy on the VPS yet (Sprint 2)
# and no reading from Atlas.
FLOW = ["Branch", "PR", "Tests", "Merge", "Mac", "VPS", "Atlas"]
DONE, NOW, WAIT, FAIL, OFF = "done", "now", "wait", "fail", "off"


@dataclass
class FlowStep:
    name: str
    state: str          # done, now, wait, fail or off (not connected)
    at: datetime | None = None
    why: str = ""


def flow(pr: PullRequest, on_mac: bool | None, mac_at: datetime | None = None,
         on_vps: bool | None = None, vps_commit: str = "") -> list[FlowStep]:
    """on_mac: True when the merge commit is in the Mac folder's HEAD, False when not yet, None when unknown.
    on_vps: the same against the commit the VPS containers were built from (their com.myonlineretail.commit label)."""
    merged = pr.state == "MERGED"
    tests = {"pass": FlowStep("Tests", DONE, why="CI green"), "fail": FlowStep("Tests", FAIL, why="CI red"),
             "pending": FlowStep("Tests", NOW, why="CI running")}.get(
        pr.checks, FlowStep("Tests", OFF, why="not connected: no CI; the thread runs the tests before the merge"))
    if merged:
        mac = FlowStep("Mac", DONE, mac_at, "merge commit in the Mac folder") if on_mac else \
            FlowStep("Mac", OFF, why="not connected: Mac folder not read") if on_mac is None else \
            FlowStep("Mac", NOW, why="merged, the Mac folder does not have it yet")
    else:
        mac = FlowStep("Mac", WAIT)
    return [FlowStep("Branch", DONE, pr.created_at, pr.branch),
            FlowStep("PR", FAIL if pr.conflict else DONE, pr.created_at, "conflict" if pr.conflict else
                     ("draft" if pr.is_draft else "open" if not merged else "")),
            tests,
            FlowStep("Merge", DONE, pr.merged_at) if merged else FlowStep("Merge", NOW if not pr.is_draft else WAIT),
            mac,
            (FlowStep("VPS", DONE, why=f"in the commit running on the VPS ({vps_commit})") if merged and on_vps else
             FlowStep("VPS", NOW, why=f"merged, the VPS runs {vps_commit}, which does not have it yet") if merged and on_vps is False else
             FlowStep("VPS", WAIT) if not merged and vps_commit else
             FlowStep("VPS", OFF, why="not connected: no commit label read from the VPS containers")),
            FlowStep("Atlas", OFF, why="not connected: no check against Atlas M10 yet")]


def current_step(steps: list[FlowStep]) -> FlowStep:
    """The first step that is failing or running; if none, the last one done."""
    for x in steps:
        if x.state in (FAIL, NOW):
            return x
    return [x for x in steps if x.state == DONE][-1]


def step_text(pr: PullRequest, steps: list[FlowStep]) -> tuple[str, str]:
    """(status word, step name) for the Now table."""
    cur = current_step(steps)
    if cur.state == FAIL:
        return "failed", cur.name
    if pr.is_draft:
        return "in progress", "PR"
    if cur.name == "Merge":
        return "ready to merge", "Merge"
    if cur.name == "Mac" and cur.state == NOW:
        return "waits for the Mac", "Mac"
    if cur.name == "VPS" and cur.state == NOW:
        return "waits for deploy", "VPS"
    if cur.name == "Tests":
        return "waits for CI", "Tests"
    if cur.name == "Mac":
        return "on the Mac", "Mac"
    if cur.name == "VPS":
        return "on the VPS", "VPS"
    return "done so far", cur.name


@dataclass
class NowRow:
    sprint: str
    status: str
    task: str
    step: str
    pr: int
    detail: str
    steps: list[FlowStep]


def now_rows(st: State, plan, prs: list[PullRequest], mac: dict[int, tuple[bool | None, datetime | None]] | None = None,
             ) -> list[NowRow]:
    """Every open PR, and every PR merged today that has not reached the Mac folder or was merged in the last hour,
    each with its place in FLOW. The full list of the day is in today_rows.
    mac maps a PR number to (merge commit in the Mac folder?, first time the panel saw it there,
    merge commit in the commit running on the VPS?, that VPS commit)."""
    mac = mac or {}
    tz, day, known = st.now_local.tzinfo, st.now_local.date(), plan.ids()
    sprint_of = {t.id: t.sprint for t in plan.tasks}
    rows: list[NowRow] = []
    for pr in sorted(prs, key=lambda p: p.number, reverse=True):
        merged_today = pr.state == "MERGED" and pr.merged_at and pr.merged_at.astimezone(tz).date() == day
        on_mac, mac_at, on_vps, vps_commit = (tuple(mac.get(pr.number, ())) + (None, None, None, ""))[:4]
        recent = merged_today and st.now_local - pr.merged_at <= timedelta(hours=1)
        if pr.state != "OPEN" and not (merged_today and (on_mac is not True or on_vps is False or recent)):
            continue
        ids = [i for i in named_ids(pr, known) if i in known]
        steps = flow(pr, on_mac, mac_at, on_vps, vps_commit or "")
        status, step = step_text(pr, steps)
        label = {"PR": "opened", "Merge": "merged", "Mac": "seen on the Mac"}
        times = " · ".join(f"{label[x.name]} {x.at.astimezone(tz):%H:%M}" for x in steps if x.at and x.name in label)
        rows.append(NowRow(sprint_of.get(ids[0], "EX") if ids else "EX", status, pr.title, step, pr.number,
                           times, steps))
    return rows


@dataclass
class TodayRow:
    at: datetime  # local time
    what: str     # merged, opened, closed, done, decided
    pr: int | None
    text: str
    tasks: str    # plan task ids, or "outside the plan"


def today_rows(st: State, plan, prs: list[PullRequest]) -> list[TodayRow]:
    """Everything that happened on the local calendar day: PRs merged, opened or closed, and DONE or DECIDED notes.
    The page is a snapshot, so a PR opened and merged between two builds still shows here, not in Now."""
    tz, day, known = st.now_local.tzinfo, st.now_local.date(), plan.ids()
    rows: list[TodayRow] = []

    def local(t):
        return t.astimezone(tz) if t else None

    for pr in prs:
        ids = [i for i in named_ids(pr, known) if i in known]
        tasks = ", ".join(ids) or "outside the plan"
        merged, created, closed = local(pr.merged_at), local(pr.created_at), local(pr.closed_at)
        if merged and merged.date() == day:
            rows.append(TodayRow(merged, "merged", pr.number, pr.title, tasks))
        elif pr.state == "CLOSED" and closed and closed.date() == day:
            rows.append(TodayRow(closed, "closed", pr.number, pr.title, tasks))
        if pr.state == "OPEN" and created and created.date() == day:
            rows.append(TodayRow(created, "opened", pr.number, pr.title, tasks))
    for j in st.notes:
        n = j.note
        at = local(n.written_at)
        if n.tag in ("DONE", "DECIDED") and at and at.date() == day:
            rows.append(TodayRow(at, n.tag.lower(), None, n.what or n.text, n.subject or "outside the plan"))
    rows.sort(key=lambda r: r.at, reverse=True)
    return rows


def ready_tasks(st: State, plan) -> tuple[list, list]:
    """Waiting plan tasks split in (ready, blocked): ready when every task it depends on is merged.
    Ready tasks can run in parallel now; blocked ones come with what they wait for."""
    ready, blocked = [], []
    for t in plan.tasks:
        if st.tasks[t.id].state != WAITING:
            continue
        missing = [d for d in t.depends_on if d in st.tasks and st.tasks[d].state != MERGED]
        (blocked if missing else ready).append((t, missing))
    return ready, blocked


def day_text(st: State) -> str:
    if st.day_label:
        return st.day_label
    return f"{st.days_left} days left" if st.days_left != 1 else "1 day left"


def stamp_date(st: State) -> str:
    d = st.now_local
    return f"{WEEKDAYS[d.weekday()]} · {MONTHS[d.month - 1]} {d.day}"
