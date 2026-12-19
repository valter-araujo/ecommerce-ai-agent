"""The CI runner on the Mac: the Lima VM `retail-ci`, its loop in tmux and the GitHub switch (docs/ci-runner-mac.md).

Read-only: `limactl list`, `tmux has-session` and `gh api` GETs. Nothing is started, stopped or changed.
The runner is ON only when all three parts are on; any other mix is shown part by part.
"""
import json
import shutil
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone

from . import config

VM_NAME = "retail-ci"
TMUX_SESSION = "retail-ci"
VARIABLE = "CI_RUNNER"
RUNNING = "Running"
TIMEOUT_S = 5
# Plan: the CI stays on until demo day and goes off that morning (CI-02); the panel reminds until it is off
OFF_BY = datetime(2026, 12, 23, 8, 0, tzinfo=config.TIMEZONE)
TURN_OFF = f"gh variable delete {VARIABLE}; tmux kill-session -t ={TMUX_SESSION}; limactl stop {VM_NAME}"

ON, OFF, PARTLY = "on", "off", "partly on"


@dataclass
class CiRunner:
    read_at: str | None = None
    vm: str | None = None          # Lima status (Running, Stopped); "" = no such VM; None = not read (no limactl here)
    loop: bool | None = None       # the tmux session that hands jobs to the VM
    variable: str | None = None    # CI_RUNNER at GitHub; "" = not set (jobs are skipped); None = not read
    busy: bool | None = None       # a GitHub runner with the VM label runs a job now
    last_run: dict | None = None   # newest workflow run: number, branch, status, conclusion, at, url
    error: str = ""

    @property
    def state(self) -> str:
        parts = [self.vm == RUNNING, bool(self.loop), self.variable == VM_NAME]
        return ON if all(parts) else OFF if not any(parts) else PARTLY

    @property
    def slot(self) -> str:
        """The Mac's CI slot as the Machines line draws it: busy, free, stopped or not installed."""
        if self.vm is None:
            return "not read"
        if self.vm == "":
            return "not installed"
        if self.state != ON:
            return "stopped"
        return "busy" if self.busy else "free"


def _vm_status(answer: str) -> str:
    for line in answer.splitlines():
        name, _, status = line.partition("\t")
        if name.strip() == VM_NAME:
            return status.strip()
    return ""


def _last_run(runs: list[dict]) -> dict | None:
    if not runs:
        return None
    r = runs[0]
    return {"number": r.get("run_number"), "branch": r.get("head_branch") or "", "status": r.get("status") or "",
            "conclusion": r.get("conclusion") or "", "at": r.get("updated_at") or r.get("created_at"),
            "url": r.get("html_url") or ""}


def _variable(run) -> str:
    """The value of CI_RUNNER, or "" when GitHub answers 404 (the variable was deleted, so CI jobs are skipped)."""
    out = run(["gh", "api", f"repos/{config.REPO}/actions/variables/{VARIABLE}"],
              capture_output=True, text=True, timeout=config.GITHUB_TIMEOUT_S)
    if out.returncode == 0:
        return json.loads(out.stdout).get("value", "")
    if "404" in (out.stderr or "") or "Not Found" in (out.stderr or ""):
        return ""
    raise subprocess.CalledProcessError(out.returncode, "gh api variable", out.stdout, out.stderr)


def _github(run, path: str):
    out = run(["gh", "api", path], capture_output=True, text=True, timeout=config.GITHUB_TIMEOUT_S, check=True)
    return json.loads(out.stdout)


def read(run=subprocess.run, which=shutil.which, offline: bool = False) -> CiRunner:
    c = CiRunner(read_at=datetime.now(timezone.utc).isoformat())
    try:
        if which("limactl"):
            listing = run(["limactl", "list", "--format", "{{.Name}}\t{{.Status}}"],
                          capture_output=True, text=True, timeout=TIMEOUT_S)
            c.vm = _vm_status(listing.stdout) if listing.returncode == 0 else None
        else:
            c.error = "limactl not found on this computer"
        if which("tmux"):
            c.loop = run(["tmux", "has-session", "-t", f"={TMUX_SESSION}"],
                         capture_output=True, text=True, timeout=TIMEOUT_S).returncode == 0
        else:
            c.loop = False
    except (subprocess.SubprocessError, OSError) as exc:
        c.error = f"Mac not read ({type(exc).__name__})"
    if offline:
        return c
    try:
        c.variable = _variable(run)
        runners = _github(run, f"repos/{config.REPO}/actions/runners?per_page=100").get("runners", [])
        c.busy = any(r.get("busy") for r in runners if VM_NAME in {label.get("name") for label in r.get("labels", [])})
        c.last_run = _last_run(_github(run, f"repos/{config.REPO}/actions/runs?per_page=1").get("workflow_runs", []))
    except (subprocess.SubprocessError, OSError, ValueError, KeyError, TypeError) as exc:
        c.error = (c.error + " · " if c.error else "") + f"GitHub not read ({type(exc).__name__})"
    return c
