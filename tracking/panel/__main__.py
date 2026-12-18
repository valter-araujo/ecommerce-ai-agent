"""Entry point: `python -m tracking.panel [--watch] [--offline]` from the repository root."""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from . import about, ci_runner, ci_slots, history, machines, render_html, render_text, sources
from .checklist import parse_checklist
from .github import Reading, _load_cache, read_prs, to_prs
from .links import IN_PROGRESS, MERGED
from .notes import judge, parse_notes
from .plan import PlanNotUnderstood, parse_plan
from .state import build

TRACKING = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO_ROOT = os.path.dirname(TRACKING)
CACHE_DIR = os.path.join(TRACKING, ".panel-cache")
CACHE = os.path.join(CACHE_DIR, "prs.json")
OUT = os.path.join(TRACKING, "panel.html")


@dataclass
class Extra:
    machines: machines.Machines
    usage: sources.Optional
    agents: sources.Optional
    ci: ci_runner.CiRunner = field(default_factory=ci_runner.CiRunner)
    slots: ci_slots.SlotReading | None = None   # the jobs of the CI slot (None offline)
    sessions: sources.Optional = field(default_factory=lambda: sources.Optional(False, why="not read"))
    history: list = field(default_factory=list)
    events: list = field(default_factory=list)
    findings: list = field(default_factory=list)
    checks: int = 0
    build_s: float = 0.0
    slowest: str = ""
    mac_flow: dict = field(default_factory=dict)


def _git_ok(*args) -> int | None:
    try:
        return subprocess.run(["git", *args], cwd=REPO_ROOT, capture_output=True, timeout=5).returncode
    except (OSError, subprocess.SubprocessError):
        return None


def vps_commit(vps) -> str:
    """The short commit the VPS runs: the com.myonlineretail.commit label of this project's containers there."""
    if not (vps.connected and vps.containers):
        return ""
    labels = {c.commit for c in vps.containers if c.commit and c.commit != "dev" and c.state == "running"}
    return sorted(labels)[0] if len(labels) == 1 else ""


def mac_flow(prs, now: datetime, deployed: str = "") -> dict:
    """For each PR merged in the last 48 h: is its merge commit in this folder's HEAD, and since when.
    Reads only the local git; never fetches. Unknown (None) when git or the commit cannot be read."""
    path = os.path.join(CACHE_DIR, "flow.json")
    try:
        with open(path, encoding="utf-8") as fh:
            seen = json.load(fh)
    except (OSError, ValueError):
        seen = {}
    out = {}
    for pr in prs:
        if not (pr.merge_sha and pr.merged_at and now - pr.merged_at < timedelta(hours=48)):
            continue
        try:
            rc = subprocess.run(["git", "merge-base", "--is-ancestor", pr.merge_sha, "HEAD"], cwd=REPO_ROOT,
                                capture_output=True, timeout=5).returncode
        except (OSError, subprocess.SubprocessError):
            out[pr.number] = (None, None)
            continue
        here = rc == 0  # 1: not an ancestor; 128: the commit is not in this folder yet
        if here:
            seen.setdefault(str(pr.number), now.isoformat())
        at = seen.get(str(pr.number))
        on_vps = None  # unknown unless the VPS commit is known and present in this folder
        if deployed and _git_ok("cat-file", "-e", f"{deployed}^{{commit}}") == 0:
            on_vps = _git_ok("merge-base", "--is-ancestor", pr.merge_sha, deployed) == 0
        out[pr.number] = (here, datetime.fromisoformat(at) if here and at else None, on_vps, deployed)
    _write_atomic(path, json.dumps(seen))
    return out


def _read(name: str) -> str:
    with open(os.path.join(TRACKING, name), encoding="utf-8") as fh:
        return fh.read()


def _workflow() -> str:
    """ci.yml, for the time limit of each job; "" when it cannot be read (the slot then says «no time limit»)."""
    try:
        with open(os.path.join(REPO_ROOT, ".github", "workflows", "ci.yml"), encoding="utf-8") as fh:
            return fh.read()
    except OSError:
        return ""


def _write_atomic(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(text)
    os.replace(tmp, path)


def _timed(fn, *args):
    t = time.monotonic()
    value = fn(*args)
    return value, time.monotonic() - t


def _machine_cache() -> dict:
    try:
        with open(os.path.join(CACHE_DIR, "machines.json"), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def _refresh_usage_in_background() -> None:
    """Start `python3 -m tracking.panel.usage` once, detached; the next run shows its reading."""
    lock = os.path.join(CACHE_DIR, "usage-refresh.started")
    try:
        if time.time() - os.path.getmtime(lock) < 15 * 60:
            return
    except OSError:
        pass
    if not shutil.which("claude"):
        return
    os.makedirs(CACHE_DIR, exist_ok=True)
    with open(lock, "w", encoding="utf-8"):
        pass
    subprocess.Popen([sys.executable, "-m", "tracking.panel.usage"], cwd=REPO_ROOT, start_new_session=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def once(offline: bool) -> str:
    started = time.monotonic()
    now = datetime.now(timezone.utc)
    try:
        plan = parse_plan(_read("plan.md"))
    except PlanNotUnderstood as exc:
        return f"plan not understood: {exc}"
    local = machines.local_settings(TRACKING)
    cache = _machine_cache()
    with ThreadPoolExecutor(max_workers=6) as pool:
        if offline:
            raw, read_at = _load_cache(CACHE)
            f_prs = None
            reading, t_prs = Reading(to_prs(raw), read_at, error="offline"), 0.0
        else:
            f_prs = pool.submit(_timed, read_prs, CACHE)
        f_mac = pool.submit(_timed, machines.read_local)
        f_vps = pool.submit(_timed, machines.read_vps, local.get("vps_ssh"))
        f_gha = pool.submit(_timed, machines.read_github_actions) if not offline else None
        f_agents = pool.submit(sources.read_agents, now) if not offline else None
        f_ci = pool.submit(ci_runner.read, offline=offline)
        f_sessions = pool.submit(sources.read_local_sessions, REPO_ROOT, now)
        if f_prs:
            reading, t_prs = f_prs.result()
        mac, t_mac = f_mac.result()
        vps, t_vps = f_vps.result()
        gha, t_gha = f_gha.result() if f_gha else (machines.GithubActions(True, error="offline"), 0.0)
    ci = f_ci.result()
    mac.runner = "in vm"
    vm = machines.read_vm(ci_runner.VM_NAME, ci.vm)
    vm.runner = ci.slot
    slots = None if offline else ci_slots.read(ci.slot, _workflow(), os.path.join(CACHE_DIR, "ci-pace.json"))
    vps = machines.keep_last_good(vps, cache.get("vps"))
    _write_atomic(os.path.join(CACHE_DIR, "machines.json"),
                  json.dumps({"vps": machines.to_json(vps) if vps.read_at else cache.get("vps"),
                              "mac": machines.to_json(mac)}))
    gha.self_hosted_only = machines.self_hosted_only(REPO_ROOT)
    m = machines.Machines(mac, vps, gha, expected_services=machines.expected_services(REPO_ROOT),
                          projects=machines.compose_projects(REPO_ROOT), fixed_names=machines.container_names(REPO_ROOT), vm=vm)

    notes, refused = parse_notes(_read("notes.txt"))
    judged = judge(notes, reading.prs, now)
    st = build(plan, reading, judged, refused, parse_checklist(_read("checklist.md")), now)

    rows = history.append(os.path.join(CACHE_DIR, "history.jsonl"), now, {
        "planned_merged": st.counts[MERGED], "planned_in_progress": st.counts[IN_PROGRESS],
        "extra_merged": st.extra_counts[MERGED],
        "mac_cpu": mac.cpu_pct, "mac_mem": mac.mem_used,
        "vps_cpu": vps.cpu_pct if vps.read_at and not vps.error else None,
        "vps_mem": vps.mem_used if vps.read_at and not vps.error else None,
        "vm_cpu": vm.cpu_pct if vm.read_at and not vm.error else None,
        "vm_mem": vm.mem_used if vm.read_at and not vm.error else None})
    usage = sources.read_usage(sources.usage_path(TRACKING, local), now)
    if not local.get("usage_file") and (not usage.connected or now - usage.read_at > timedelta(minutes=15)):
        _refresh_usage_in_background()
    agents = f_agents.result() if f_agents else sources.Optional(False, why="offline")
    ext = Extra(m, usage, agents, ci, slots, f_sessions.result(), rows,
                about.events(reading.prs, judged, now))
    ext.mac_flow = mac_flow(reading.prs, now, vps_commit(vps))
    ext.findings, ext.checks = about.findings(st, plan, reading.prs, m)
    times = {"pull_requests": t_prs, "this_computer": t_mac, "vps": t_vps, "github_actions": t_gha}
    slow = max(times, key=times.get)
    ext.build_s, ext.slowest = time.monotonic() - started, f"{slow} {times[slow]:.1f} s"
    _write_atomic(OUT, render_html.render(st, plan, reading.prs, ext))
    return render_text.render(st, plan, reading.prs, ext)


PANEL_DIR = os.path.dirname(os.path.abspath(__file__))


def code_signature(folder: str = PANEL_DIR) -> tuple:
    """Name, size and change time of the panel's own .py files. A `git pull` that changes the panel changes it."""
    out = []
    for name in sorted(os.listdir(folder)):
        if name.endswith(".py"):
            st = os.stat(os.path.join(folder, name))
            out.append((name, st.st_size, st.st_mtime_ns))
    return tuple(out)


def main() -> int:
    ap = argparse.ArgumentParser(description="Sprint panel: terminal board and tracking/panel.html")
    ap.add_argument("--watch", action="store_true", help="recompute every --every seconds; the page reloads itself")
    ap.add_argument("--every", type=int, default=60, help="seconds between builds with --watch (default 60, minimum 30)")
    ap.add_argument("--offline", action="store_true", help="do not call gh; use the last good answer")
    args = ap.parse_args()
    started_code = code_signature()
    while True:
        board = once(args.offline)
        if args.watch:
            sys.stdout.write("\033[2J\033[H")
        print(board)
        print(f"\npage: {OUT}")
        if not args.watch:
            return 0
        time.sleep(max(30, args.every))
        if code_signature() != started_code:
            # --watch keeps the modules it loaded at start; after a pull that changed the panel, start again with
            # the new code, so the page never shows an old version's rules (Dec 16: Agents showed the pre-PR 48 count)
            print("panel code changed: restarting with the new version", flush=True)
            os.execv(sys.executable, [sys.executable, "-m", "tracking.panel", *sys.argv[1:]])


if __name__ == "__main__":
    sys.exit(main())
