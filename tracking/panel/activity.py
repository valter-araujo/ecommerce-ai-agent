"""Words both renderers use for the CI runner and the agents: what runs where, and what each thread is doing now."""
from datetime import datetime

from . import config
from .ci_runner import OFF, OFF_BY, ON, TURN_OFF, VM_NAME, CiRunner

RUN_WORD = {"in_progress": "running", "queued": "queued", "waiting": "queued", "pending": "queued"}
AGENT_ORDER = {"working": 0, "PR open": 1, "recent": 2}
STATE_WORD = {"working": "working", "PR open": "waits for review", "recent": "quiet"}
DOING_WIDTH = 70


def age(iso: str | None, now: datetime) -> str:
    """«20:03 · 2 min ago»: the local time and how long ago."""
    if not iso:
        return "?"
    minutes = int((now - datetime.fromisoformat(iso.replace("Z", "+00:00"))).total_seconds() // 60)
    ago = f"{minutes} min ago" if minutes < 60 else f"{minutes // 60} h {minutes % 60:02d} ago"
    return f"{_local(iso)} · {ago}"


def countdown(now: datetime) -> str:
    left = int((OFF_BY - now).total_seconds() // 60)
    return "now" if left <= 0 else f"in {left // 60} h {left % 60:02d}" if left >= 60 else f"in {left} min"


def short(text: str, width: int = DOING_WIDTH) -> str:
    return text if len(text) <= width else text[: width - 1].rstrip() + "…"


def _local(iso: str | None) -> str:
    if not iso:
        return "?"
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(config.TIMEZONE).strftime("%H:%M")


def ci_parts(ci: CiRunner) -> list[str]:
    """One fact per part of the runner, in the order a job goes through them."""
    vm = "VM not read" if ci.vm is None else f"VM {VM_NAME} not created" if ci.vm == "" else f"VM {VM_NAME} {ci.vm}"
    loop = "loop not read" if ci.loop is None else f"tmux {'on' if ci.loop else 'off'}"
    var = "CI_RUNNER not read" if ci.variable is None else \
        f"CI_RUNNER={ci.variable}" if ci.variable else "CI_RUNNER not set (jobs skipped)"
    job = "" if ci.busy is None else "running a job" if ci.busy else "no job now"
    return [x for x in (vm, loop, var, job) if x]


def last_run(ci: CiRunner) -> str:
    r = ci.last_run
    if not r:
        return "last run not read" if ci.variable is None else "no run yet"
    result = r["conclusion"] or RUN_WORD.get(r["status"], r["status"])
    return f"last run #{r['number']} {r['branch']} {result} at {_local(r['at'])}"


def ci_reminder(ci: CiRunner, now: datetime) -> str:
    """While any part is on: when and how to turn it off. Nothing once it is off."""
    if ci.state == OFF:
        return ""
    when = OFF_BY.strftime("%b %d %H:%M BRT") + f" ({countdown(now)})"
    late = now >= OFF_BY
    return f"{'LATE: ' if late else ''}turn off by {when} (before the dry run): {TURN_OFF}"


def ci_word(ci: CiRunner) -> str:
    return {ON: "on", OFF: "off"}.get(ci.state, "partly on")


def agent_rows(items: list[dict]) -> list[dict]:
    """Working first, then waits for review, then recent; newest push first inside each group."""
    newest_first = sorted(items, key=lambda x: x.get("last_push") or "", reverse=True)
    return sorted(newest_first, key=lambda x: AGENT_ORDER.get(x["state"], len(AGENT_ORDER)))


def agent_line(x: dict) -> str:
    pr = f" #{x['pr']}" if x.get("pr") else ""
    ci = f" · CI {x['ci']}" if x.get("ci") else ""
    return f"{x['name']}{pr} · {STATE_WORD.get(x['state'], x['state'])} · push {_local(x.get('last_push'))}{ci} · {x.get('doing') or '?'}"
