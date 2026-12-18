"""What the CI slot of the Mac VM runs now, as in the reference panel (ravis-wt/panel/vm_slots.py): the job, its pull
request, the step it is on out of the steps GitHub lists for it, its minutes against timeout-minutes in ci.yml, its pace
against its own earlier green runs, and the jobs still waiting for the slot.

Read only: `gh api` GETs of workflow runs and their jobs. The step count M is GitHub's own step list of the job (it
exists once the job starts); it is never estimated.
"""
import json
import os
import re
import statistics
import subprocess
from dataclasses import dataclass, field
from datetime import datetime, timezone

from . import config

RUNNER_PREFIX = "retail-ci-"           # loop.sh names every JIT runner retail-ci-<UTC time>
ACTIVE_RUN = ("queued", "in_progress", "waiting", "pending", "requested")
RUNS_READ = 30
PACE_RUNS = 5                          # the usual time is the median of this many green runs of the same job
PACE_RUNS_NEEDED = 3                   # fewer runs than this are no «usual» yet: the dial says learning
PACE_MAX_AGE_S = 30 * 60               # the green runs are read again after this long
MIN_USUAL_SECONDS = 20                 # a shorter usual time is noise (installs from cache take seconds)
ADVANCING_S = 120                      # a step that finished in the last 2 minutes: the job is advancing
NEAR_LIMIT = 0.8                       # past this share of its time limit a job is near its limit
PACE_SLOW, ON_TIME = 0.8, 1.0

JOB_NAME = re.compile(r"^    name:\s*(.+?)\s*$")
JOB_TIMEOUT = re.compile(r"^    timeout-minutes:\s*(\d+)")

FREE, RUNNING, NEAR, STOPPED, NOT_READ = "free", "running", "near its time limit", "stopped", "not read"
STARTING, ADVANCING, NO_CHANGE, STUCK = "starting", "advancing", "no change", "stuck"


@dataclass(frozen=True)
class Waiting:
    run: int
    branch: str
    pull_request: int | None
    jobs: tuple            # job names still queued
    since: datetime


@dataclass(frozen=True)
class Slot:
    state: str = FREE
    pull_request: int | None = None
    title: str = ""
    branch: str = ""
    job: str = ""
    step: str = ""                   # the step in progress
    steps_done: int = 0
    step_names: tuple = ()
    minutes: int = 0
    limit_minutes: int | None = None
    situation: str = ""              # starting, advancing, no change, stuck
    step_minutes: int = 0            # minutes on the step in progress (GitHub's started_at of that step)
    pace: float | None = None        # usual time / time taken; None = no usual yet
    url: str = ""
    sprint: str = ""                 # «S2»: the sprint of the pull request's task, else the sprint of today (render_html)

    @property
    def short_job(self) -> str:
        """«backend» for «backend (lint, unit, local Atlas, replay)»: the job as the reference panel names it."""
        return self.job.split(" (")[0]

    @property
    def steps(self) -> int:
        return len(self.step_names)


@dataclass
class SlotReading:
    read_at: datetime | None = None
    slot: Slot = field(default_factory=Slot)
    queue: list = field(default_factory=list)       # [Waiting], oldest first
    error: str = ""


def job_limits(workflow_text: str) -> dict:
    """{job display name: timeout-minutes} by a line scan of the workflow (the panel uses the stdlib only)."""
    limits, name = {}, None
    for line in workflow_text.splitlines():
        named, limited = JOB_NAME.match(line), JOB_TIMEOUT.match(line)
        if named:
            name = named.group(1).strip("'\"")
        elif limited and name:
            limits[name] = int(limited.group(1))
    return limits


def _at(text: str | None) -> datetime | None:
    return datetime.fromisoformat(text.replace("Z", "+00:00")) if text else None


def step_marks(job: dict) -> dict:
    """{steps done: seconds from the start of the job to that many steps done} for one finished job."""
    started = _at(job.get("started_at"))
    if not started:
        return {}
    marks = {}
    for done, step in enumerate(job.get("steps") or [], start=1):
        ended = _at(step.get("completed_at"))
        if step.get("status") != "completed" or not ended:
            break
        marks[done] = (ended - started).total_seconds()
    return marks


def usual_times(green_jobs: list[dict]) -> dict:
    """{job name: {steps done: median seconds}} from finished green jobs; a mark needs PACE_RUNS_NEEDED runs."""
    seen: dict = {}
    for job in green_jobs:
        for done, seconds in step_marks(job).items():
            seen.setdefault(job["name"], {}).setdefault(done, []).append(seconds)
    usual = {}
    for name, marks in seen.items():
        usual[name] = {done: statistics.median(times[:PACE_RUNS]) for done, times in marks.items()
                       if len(times) >= PACE_RUNS_NEEDED and statistics.median(times[:PACE_RUNS]) >= MIN_USUAL_SECONDS}
    return usual


def pace_of(elapsed: float, done: int, reached_done_after: float | None, usual: dict) -> float | None:
    """The reference rule: past the usual time of the next step, the pace is that time over the time taken; else the
    usual time to get where the job is over the time it took to get there; else on time when the next step has a usual."""
    usual_next, usual_here = usual.get(done + 1), usual.get(done)
    if usual_next and elapsed > usual_next:
        return usual_next / elapsed
    if usual_here and reached_done_after:
        return usual_here / reached_done_after
    return ON_TIME if usual_next else None


def _situation(done: int, since_last_step: float | None, near: bool, pace: float | None) -> str:
    if done == 0:
        return STARTING
    if since_last_step is not None and since_last_step <= ADVANCING_S:
        return ADVANCING
    return STUCK if near and (pace is None or pace < PACE_SLOW) else NO_CHANGE


def busy_slot(job: dict, run: dict, limits: dict, usual: dict, now: datetime) -> Slot:
    """The slot drawn from the job a retail-ci runner runs now."""
    steps = job.get("steps") or []
    started = _at(job.get("started_at")) or now
    elapsed = (now - started).total_seconds()
    marks = step_marks(job)
    done = len(marks)
    current = steps[done] if done < len(steps) else {}
    step_started = _at(current.get("started_at"))
    last_end = started.timestamp() + marks[done] if done else None
    limit = limits.get(job.get("name", ""))
    minutes = max(0, int(elapsed // 60))
    near = limit is not None and minutes >= NEAR_LIMIT * limit
    pace = pace_of(elapsed, done, marks.get(done), usual.get(job.get("name", ""), {}))
    prs = run.get("pull_requests") or []
    return Slot(state=NEAR if near else RUNNING, pull_request=prs[0].get("number") if prs else None,
                title=run.get("display_title") or "", branch=run.get("head_branch") or "", job=job.get("name", ""),
                step=current.get("name", ""), steps_done=done, step_names=tuple(s.get("name", "") for s in steps),
                minutes=minutes, limit_minutes=limit,
                situation=_situation(done, now.timestamp() - last_end if last_end else None, near, pace),
                step_minutes=max(0, int((now - step_started).total_seconds() // 60)) if step_started else 0,
                pace=pace, url=job.get("html_url") or "")


def queue_of(runs_with_jobs: list[tuple[dict, list[dict]]]) -> list[Waiting]:
    """The jobs still waiting for the slot, one entry per run, oldest first; a run with no job yet (its concurrency
    group waits) counts too."""
    out = []
    for run, jobs in runs_with_jobs:
        waiting = [j for j in jobs if j.get("status") in ("queued", "waiting", "pending")]
        if waiting or (not jobs and run.get("status") in ACTIVE_RUN):
            prs = run.get("pull_requests") or []
            since = min((_at(j.get("created_at")) for j in waiting), default=None) or _at(run.get("created_at"))
            out.append(Waiting(run.get("run_number"), run.get("head_branch") or "", prs[0].get("number") if prs else None,
                               tuple(j.get("name", "").split(" (")[0] for j in waiting), since))
    return sorted(out, key=lambda w: w.since)


def build(runs_with_jobs, limits: dict, usual: dict, runner_slot: str, now: datetime) -> SlotReading:
    """The slot from the jobs GitHub reports, with the CI runner state of ci_runner.CiRunner.slot."""
    reading = SlotReading(read_at=now, queue=queue_of(runs_with_jobs))
    running = [(run, job) for run, jobs in runs_with_jobs for job in jobs
               if job.get("status") == "in_progress" and (job.get("runner_name") or "").startswith(RUNNER_PREFIX)]
    if running:
        run, job = max(running, key=lambda pair: pair[1].get("started_at") or "")
        reading.slot = busy_slot(job, run, limits, usual, now)
    elif runner_slot in ("stopped", "not installed", "not read"):
        reading.slot = Slot(state=STOPPED if runner_slot != "not read" else NOT_READ)
    return reading


# --- reading GitHub (the only part that runs a command) ---------------------------------------------------------

def _gh(run, path: str):
    out = run(["gh", "api", path], capture_output=True, text=True, timeout=config.GITHUB_TIMEOUT_S, check=True)
    return json.loads(out.stdout)


def _jobs(run, run_id) -> list[dict]:
    return _gh(run, f"repos/{config.REPO}/actions/runs/{run_id}/jobs?per_page=100").get("jobs", [])


def _usual(run, cache_path: str, now: datetime) -> dict:
    """Usual step times from the newest green runs, kept in the panel cache for PACE_MAX_AGE_S."""
    try:
        with open(cache_path, encoding="utf-8") as fh:
            cached = json.load(fh)
        if now.timestamp() - cached["at"] < PACE_MAX_AGE_S:
            return {name: {int(k): v for k, v in marks.items()} for name, marks in cached["usual"].items()}
    except (OSError, ValueError, KeyError):
        pass
    green = _gh(run, f"repos/{config.REPO}/actions/runs?status=success&per_page={PACE_RUNS}").get("workflow_runs", [])
    jobs = [job for r in green for job in _jobs(run, r["id"]) if job.get("conclusion") == "success"]
    usual = usual_times(jobs)
    os.makedirs(os.path.dirname(cache_path), exist_ok=True)
    with open(cache_path, "w", encoding="utf-8") as fh:
        json.dump({"at": now.timestamp(), "usual": usual}, fh)
    return usual


def read(runner_slot: str, workflow_text: str, cache_path: str, run=subprocess.run, now: datetime | None = None) -> SlotReading:
    now = now or datetime.now(timezone.utc)
    try:
        runs = _gh(run, f"repos/{config.REPO}/actions/runs?per_page={RUNS_READ}").get("workflow_runs", [])
        active = [(r, _jobs(run, r["id"])) for r in runs if r.get("status") in ACTIVE_RUN]
        usual = _usual(run, cache_path, now) if any(j.get("status") == "in_progress" for _, js in active for j in js) else {}
        return build(active, job_limits(workflow_text), usual, runner_slot, now)
    except (subprocess.SubprocessError, OSError, ValueError, KeyError, TypeError) as exc:
        return SlotReading(read_at=None, error=f"GitHub jobs not read ({type(exc).__name__})")
