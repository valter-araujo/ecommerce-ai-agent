"""Link pull requests to plan tasks by name only, and derive each task's state.

Rules (from the panel spec, section 5 and 10.4):
- Title starting with `ID:` or `ID1, ID2 and ID3:` links all those ids.
- Title ending with `(ID)` or `(ID1, ID2)` links those ids (every item must be an id).
- Branch `t/<id>` or `t-<id>` (lower case, optional suffix) links that id.
- A branch ending in `-prep` links but never closes the task.
- A PR that names no plan task is an EXTRA. There is no "unclassified".
- A merged task never goes back: later open PRs naming it are extra follow-ups.
- A DONE note closes a task only when no open PR names it.
"""
import re
from dataclasses import dataclass, field
from datetime import datetime

from .plan import TASK_ID, Plan

PREFIX = re.compile(r"^\s*([^:]+):")
LIST_SEP = re.compile(r"\s*(?:,|&|\band\b|\be\b)\s*")
SUFFIX = re.compile(r"\(([^()]+)\)\s*$")
ITEM_LINE = re.compile(r"^\s*Item:\s*(" + TASK_ID + r")\s*$", re.MULTILINE)

WAITING, IN_PROGRESS, MERGED = "waiting", "in progress", "merged"


@dataclass(frozen=True)
class PullRequest:
    number: int
    title: str
    branch: str
    state: str  # OPEN, MERGED or CLOSED
    merged_at: datetime | None = None
    body: str = ""
    is_draft: bool = False
    checks: str = "none"  # pass, fail, pending or none
    conflict: bool = False
    created_at: datetime | None = None
    closed_at: datetime | None = None
    merge_sha: str = ""


def title_ids(title: str) -> list[str]:
    m = PREFIX.match(title)
    if m and "/" not in m.group(1):
        parts = [p for p in LIST_SEP.split(m.group(1).strip()) if p]
        if parts and all(re.fullmatch(TASK_ID, p) for p in parts):
            return parts
    m = SUFFIX.search(title)
    if m:  # `(ID)` or `(ID1, ID2)` at the end; every item must be a task id
        parts = [p for p in LIST_SEP.split(m.group(1).strip()) if p]
        if parts and all(re.fullmatch(TASK_ID, p) for p in parts):
            return parts
    return []


def branch_ids(branch: str, known: set[str]) -> list[str]:
    b = branch.lower()
    for prefix in ("t/", "t-"):
        if b.startswith(prefix):
            rest = b[len(prefix):]
            return [i for i in known
                    if rest == i.lower() or rest.startswith(i.lower() + "-")]
    return []


def is_prep(pr: PullRequest) -> bool:
    return pr.branch.lower().endswith("-prep")


def named_ids(pr: PullRequest, known: set[str]) -> list[str]:
    ids = title_ids(pr.title) or branch_ids(pr.branch, known)
    return list(dict.fromkeys(ids))


@dataclass
class TaskState:
    state: str = WAITING
    prs: list[int] = field(default_factory=list)
    by_note: bool = False


@dataclass
class Extra:
    name: str
    state: str
    prs: list[int]


def extra_name(pr: PullRequest) -> str:
    ids = title_ids(pr.title)
    if ids:
        return ids[0]
    m = ITEM_LINE.search(pr.body or "")
    return m.group(1) if m else f"PR#{pr.number}"


def derive(plan: Plan, prs: list[PullRequest], done_ids: set[str],
           sprint_start: datetime | None = None) -> tuple[dict[str, TaskState], list[Extra]]:
    known = plan.ids()
    states = {t.id: TaskState() for t in plan.tasks}
    merged_by_pr: dict[str, list[int]] = {}
    open_by_pr: dict[str, list[int]] = {}
    extra_prs: list[PullRequest] = []

    for pr in prs:
        ids = [i for i in named_ids(pr, known) if i in known]
        if not ids:
            extra_prs.append(pr)
            continue
        for i in ids:
            if pr.state == "MERGED" and not is_prep(pr):
                merged_by_pr.setdefault(i, []).append(pr.number)
            elif pr.state == "OPEN" or (pr.state == "MERGED" and is_prep(pr)):
                open_by_pr.setdefault(i, []).append(pr.number)

    for tid, st in states.items():
        if tid in merged_by_pr:
            st.state, st.prs = MERGED, merged_by_pr[tid]
            for n in open_by_pr.get(tid, []):  # follow-up work on a merged task
                pr = next(p for p in prs if p.number == n)
                if pr.state == "OPEN":
                    extra_prs.append(pr)
        elif tid in open_by_pr:
            st.state, st.prs = IN_PROGRESS, open_by_pr[tid]
        elif tid in done_ids:
            st.state, st.by_note = MERGED, True

    groups: dict[str, list[PullRequest]] = {}
    for pr in extra_prs:
        if pr.state == "MERGED" and pr.merged_at and sprint_start and \
                extra_name(pr).startswith("PR#") and pr.merged_at < sprint_start:
            continue
        groups.setdefault(extra_name(pr), []).append(pr)
    extras = []
    for name, group in groups.items():
        if all(p.state == "CLOSED" for p in group):
            continue  # an extra whose PRs all closed unmerged does not exist
        state = IN_PROGRESS if any(p.state == "OPEN" for p in group) else MERGED
        extras.append(Extra(name, state, sorted(p.number for p in group)))
    extras.sort(key=lambda e: max(e.prs), reverse=True)
    return states, extras
