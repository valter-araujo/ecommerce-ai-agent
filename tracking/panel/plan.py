"""Read the sprint plan table from tracking/plan.md. Pure: text in, tasks out."""
import re
from dataclasses import dataclass
from datetime import date

from . import config

TASK_ID = r"[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)*-\d{2}"
BOLD_ID = re.compile(r"\*\*(" + TASK_ID + r")\*\*")
APPROVED = re.compile(r"^>\s*\**Aprovado por", re.MULTILINE | re.IGNORECASE)
DUE = re.compile(r"^(\d{1,2})/(\d{1,2})$")


class PlanNotUnderstood(ValueError):
    """Raised when the file has too few tasks to be the real plan."""


@dataclass(frozen=True)
class Task:
    id: str
    sprint: str
    text: str
    delivery: str
    depends_on: tuple[str, ...]
    owner: str
    due: date | None


@dataclass(frozen=True)
class Sprint:
    key: str
    name: str
    start: date | None
    end: date | None


@dataclass(frozen=True)
class Plan:
    tasks: tuple[Task, ...]
    approved: bool
    sprint_list: tuple[Sprint, ...] = ()

    def sprint(self, key: str) -> Sprint:
        return next((s for s in self.sprint_list if s.key == key), Sprint(key, key, None, None))

    def current_sprint(self, today: date) -> Sprint | None:
        for s in self.sprint_list:
            if s.end and s.end >= today:
                return s
        return self.sprint_list[-1] if self.sprint_list else None

    def ids(self) -> set[str]:
        return {t.id for t in self.tasks}

    def sprints(self) -> list[str]:
        seen: list[str] = []
        for t in self.tasks:
            if t.sprint not in seen:
                seen.append(t.sprint)
        return seen


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _due(cell: str, year: int) -> date | None:
    m = DUE.match(cell.strip())
    return date(year, int(m.group(2)), int(m.group(1))) if m else None


def _depends(cell: str) -> tuple[str, ...]:
    return tuple(re.findall(TASK_ID, cell))


def parse_plan(text: str, year: int = config.PLAN_YEAR,
               min_tasks: int = config.MIN_PLAUSIBLE_TASKS) -> Plan:
    """Columns: Sprint | Task (**ID** text) | Delivery | Depends on | Owner | Due."""
    tasks: list[Task] = []
    sprints: list[Sprint] = []
    for line in text.splitlines():
        if not line.lstrip().startswith("|"):
            continue
        cells = _cells(line)
        if len(cells) == 4 and _due(cells[2], year) and _due(cells[3], year):
            sprints.append(Sprint(cells[0], cells[1], _due(cells[2], year), _due(cells[3], year)))
            continue
        if len(cells) < 6:
            continue
        m = BOLD_ID.search(cells[1])
        if not m:
            continue
        text_rest = BOLD_ID.sub("", cells[1], count=1).replace("`", "").strip()
        tasks.append(Task(
            id=m.group(1), sprint=cells[0], text=text_rest, delivery=cells[2],
            depends_on=_depends(cells[3]), owner=cells[4], due=_due(cells[5], year)))
    if len(tasks) < min_tasks:
        raise PlanNotUnderstood(f"plan has {len(tasks)} tasks; expected at least {min_tasks}")
    approved = bool(APPROVED.search(text))
    return Plan(tasks=tuple(tasks), approved=approved, sprint_list=tuple(sprints))
